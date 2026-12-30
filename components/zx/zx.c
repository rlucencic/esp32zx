/*
 * The machine: memory map and paging, I/O decoding, the interrupt, the
 * frame loop with the TR-DOS paging and the tape traps.
 *
 *   128K, +2: $7FFD (A15 = 0, A1 = 0): bits 0-2 RAM bank at $C000, 3 shadow
 *             screen (bank 7), 4 ROM (0 editor, 1 48 BASIC), 5 lock
 *   +3:       $7FFD (A15-14 = 01, A1 = 0) as above, $1FFD (A15-12 = 0001,
 *             A1 = 0): bit 0 all-RAM modes (bits 1-2 pick one), else bit 2
 *             is the ROM number's high bit; bit 3 the disk motor
 *   ULA:      any even port: keyboard and EAR in; border, MIC, beeper out
 *   AY:       $FFFD select / read, $BFFD write
 *   +3 FDC:   $2FFD status, $3FFD data
 *   Kempston: A7-A5 = 0 (port $1F)
 *   Beta 128: $1F $3F $5F $7F $FF while its ROM is paged in
 */
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "zx_internal.h"
#include "emudbg.h"
#include "upd765.h"

zx_t zx;

static uint8_t *s_rom_sink;     /* writes to ROM go here */


/* ---- Memory ---- */

static inline uint8_t *bank(int n)
{
    return zx.cfg.ram + n * 0x4000;
}

static int rom_number(void)
{
    if (zx.plus3) {
        return ((zx.p7ffd >> 4) & 1) | ((zx.p1ffd >> 1) & 2);
    }
    return (zx.p7ffd >> 4) & 1;
}

/* ---- Interface 2: a ROM cartridge over the internal ROM (ROMCS) ---- */

static struct {
    uint8_t *rom;               /* ZX_CART_SIZE bytes */
    char path[256];
} s_cart;

bool zx_cart_mapped(void)
{
    return s_cart.rom != NULL && !zx.plus3;     /* the +2A/+3 have no ROMCS */
}

bool zx_cart_insert(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (f == NULL) {
        return false;
    }
    uint8_t *rom = NULL;
    long size = -1;
    if (fseek(f, 0, SEEK_END) == 0) {
        size = ftell(f);
    }
    if (size == ZX_CART_SIZE && fseek(f, 0, SEEK_SET) == 0) {
        rom = zx_malloc(ZX_CART_SIZE);
        if (rom != NULL && fread(rom, 1, ZX_CART_SIZE, f) != ZX_CART_SIZE) {
            free(rom);
            rom = NULL;
        }
    }
    fclose(f);
    if (rom == NULL) {
        ZX_LOG("not an Interface 2 cartridge (16384 bytes): %s (%ld bytes)", path, size);
        return false;
    }
    free(s_cart.rom);
    s_cart.rom = rom;
    snprintf(s_cart.path, sizeof(s_cart.path), "%s", path);
    return true;
}

void zx_cart_eject(void)
{
    free(s_cart.rom);
    s_cart.rom = NULL;
    s_cart.path[0] = 0;
}

const char *zx_cart_path(void)
{
    return s_cart.rom != NULL ? s_cart.path : NULL;
}

/* ---- Interface 1 / Microdrive (.MDR, 254 sectors x 543 bytes + WP byte) ---- */

#define MDR_SECTORS     254
#define MDR_SEC_BYTES   543
#define MDR_RAW_BYTES   (12 + 15 + 12 + 528)   /* 567 bytes per sector with preambles */

static struct {
    uint8_t *data;              /* ZX_MDR_BYTES when inserted */
    char path[256];
    bool read_only, dirty;
    uint8_t motors;             /* 8-drive shift register (bit 0 = MDV1) */
    uint8_t ctrl;               /* last write to port $EF */
    int sector, pos;            /* head position on MDV1 loop */
    int wr_stage;               /* 0=wait sync, 1=writing header, 2=writing data */
    int wr_zeros, wr_ffs, wr_idx;
} s_mdr;

bool zx_mdr_insert(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) {
        return false;
    }
    long size = -1;
    if (fseek(f, 0, SEEK_END) == 0) {
        size = ftell(f);
    }
    if (size != (long)ZX_MDR_BYTES || fseek(f, 0, SEEK_SET) != 0) {
        fclose(f);
        return false;
    }
    uint8_t *buf = zx_malloc(ZX_MDR_BYTES);
    if (!buf || fread(buf, 1, ZX_MDR_BYTES, f) != ZX_MDR_BYTES) {
        free(buf);
        fclose(f);
        return false;
    }
    fclose(f);
    zx_mdr_eject();
    s_mdr.data = buf;
    snprintf(s_mdr.path, sizeof(s_mdr.path), "%s", path);
    FILE *rw = fopen(path, "r+b");
    s_mdr.read_only = (rw == NULL) || (buf[ZX_MDR_BYTES - 1] != 0);
    if (rw) {
        fclose(rw);
    }
    s_mdr.dirty = false;
    s_mdr.sector = 0;
    s_mdr.pos = 0;
    s_mdr.wr_stage = 0;
    return true;
}

bool zx_mdr_flush(void)
{
    if (!s_mdr.data || !s_mdr.dirty || s_mdr.read_only) {
        return true;
    }
    FILE *f = fopen(s_mdr.path, "r+b");
    if (!f) {
        return false;
    }
    bool ok = fwrite(s_mdr.data, 1, ZX_MDR_BYTES, f) == ZX_MDR_BYTES;
    ok = (fclose(f) == 0) && ok;
    if (ok) {
        s_mdr.dirty = false;
    }
    return ok;
}

void zx_mdr_eject(void)
{
    zx_mdr_flush();
    free(s_mdr.data);
    s_mdr.data = NULL;
    s_mdr.path[0] = 0;
    s_mdr.dirty = false;
    s_mdr.read_only = false;
    s_mdr.sector = s_mdr.pos = 0;
}

const char *zx_mdr_path(void)
{
    return s_mdr.data ? s_mdr.path : NULL;
}

bool zx_mdr_write_protected(void)
{
    return !s_mdr.data || s_mdr.read_only;
}

bool zx_mdr_dirty(void)
{
    return s_mdr.data && s_mdr.dirty;
}

bool zx_mdr_create(const char *path)
{
    FILE *f = fopen(path, "wbx");
    if (!f) {
        return false;
    }
    uint8_t *buf = zx_calloc(1, ZX_MDR_BYTES);
    if (!buf) {
        fclose(f);
        remove(path);
        return false;
    }
    bool ok = fwrite(buf, 1, ZX_MDR_BYTES, f) == ZX_MDR_BYTES;
    ok = (fclose(f) == 0) && ok;
    free(buf);
    if (!ok) {
        remove(path);
    }
    return ok;
}

static void mdr_advance(void)
{
    if (++s_mdr.pos >= MDR_RAW_BYTES) {
        s_mdr.pos = 0;
        if (++s_mdr.sector >= MDR_SECTORS) {
            s_mdr.sector = 0;
        }
    }
}

static uint8_t if1_in(uint16_t port)
{
    uint8_t sel = (port >> 3) & 3;
    if (sel == 1) {                     /* $EF: status */
        uint8_t st = 0xF8;              /* DTR/NET/unused high */
        if ((s_mdr.motors & 1) && s_mdr.data) {
            if (!s_mdr.read_only) {
                st |= 0x01;             /* bit 0 = 1: writable */
            }
            bool gap = (s_mdr.pos < 12) || (s_mdr.pos >= 27 && s_mdr.pos < 39);
            bool sync = (s_mdr.pos == 10 || s_mdr.pos == 11 || s_mdr.pos == 37 || s_mdr.pos == 38);
            if (!sync) st |= 0x02;      /* bit 1 = 0: SYNC */
            if (!gap)  st |= 0x04;      /* bit 2 = 0: GAP */
            mdr_advance();
        } else {
            st |= 0x06;                 /* no sync, no gap when motor off */
        }
        return st;
    }
    if (sel == 0) {                     /* $E7: Microdrive data */
        if (!(s_mdr.motors & 1) || !s_mdr.data) {
            return 0xFF;
        }
        const uint8_t *sec = s_mdr.data + (size_t)s_mdr.sector * MDR_SEC_BYTES;
        uint8_t b = 0x00;
        if (s_mdr.pos < 10 || (s_mdr.pos >= 27 && s_mdr.pos < 37)) {
            b = 0x00;
        } else if (s_mdr.pos < 12 || (s_mdr.pos >= 37 && s_mdr.pos < 39)) {
            b = 0xFF;
        } else if (s_mdr.pos < 27) {
            b = sec[s_mdr.pos - 12];
        } else {
            b = sec[15 + (s_mdr.pos - 39)];
        }
        mdr_advance();
        return b;
    }
    return 0xFF;                        /* $F7: RS-232/Net */
}

static void if1_out(uint16_t port, uint8_t v)
{
    uint8_t sel = (port >> 3) & 3;
    if (sel == 1) {                     /* $EF: control */
        if (!(s_mdr.ctrl & 0x02) && (v & 0x02)) {
            /* Rising edge of COM CLK shifts inverted COM DATA into motor register */
            s_mdr.motors = (uint8_t)(((s_mdr.motors << 1) | (!(v & 0x01) ? 1 : 0)) & 0xFF);
        }
        if ((v & 0x04) && !(s_mdr.ctrl & 0x04)) {
            s_mdr.wr_stage = 0;         /* switched back to read */
        }
        s_mdr.ctrl = v;
    } else if (sel == 0) {              /* $E7: Microdrive write */
        if (!(s_mdr.motors & 1) || !s_mdr.data || s_mdr.read_only || (s_mdr.ctrl & 0x04)) {
            return;
        }
        uint8_t *sec = s_mdr.data + (size_t)s_mdr.sector * MDR_SEC_BYTES;
        if (s_mdr.wr_stage == 0) {
            if (v == 0x00) {
                s_mdr.wr_zeros++;
                s_mdr.wr_ffs = 0;
            } else if (v == 0xFF && s_mdr.wr_zeros >= 4) {
                if (++s_mdr.wr_ffs == 2) {
                    s_mdr.wr_stage = (s_mdr.pos < 27) ? 1 : 2;
                    s_mdr.wr_idx = 0;
                    s_mdr.wr_zeros = s_mdr.wr_ffs = 0;
                }
            } else {
                s_mdr.wr_zeros = s_mdr.wr_ffs = 0;
            }
        } else if (s_mdr.wr_stage == 1) {
            sec[s_mdr.wr_idx++] = v;
            s_mdr.dirty = true;
            if (s_mdr.wr_idx >= 15) {
                s_mdr.wr_stage = 0;
                s_mdr.pos = 27;
            }
        } else if (s_mdr.wr_stage == 2) {
            sec[15 + s_mdr.wr_idx++] = v;
            s_mdr.dirty = true;
            if (s_mdr.wr_idx >= 528) {
                s_mdr.wr_stage = 0;
                s_mdr.pos = 0;
                if (++s_mdr.sector >= MDR_SECTORS) {
                    s_mdr.sector = 0;
                }
            }
        }
    }
}

bool zx_basic_rom(void)
{
    if (zx.trdos_active || zx.if1_active || (zx.plus3 && (zx.p1ffd & 1)) || zx_cart_mapped()) {
        return false;
    }
    return rom_number() == (zx.plus3 ? 3 : 1);
}

void mem_update(void)
{
    static const uint8_t special[4][4] = {
        { 0, 1, 2, 3 }, { 4, 5, 6, 7 }, { 4, 5, 6, 3 }, { 4, 7, 6, 3 },
    };
    int banks[4] = { -1, 5, 2, zx.p7ffd & 7 };
    if (zx.plus3 && (zx.p1ffd & 1)) {
        for (int i = 0; i < 4; i++) {
            banks[i] = special[(zx.p1ffd >> 1) & 3][i];
        }
    }
    for (int i = 0; i < 4; i++) {
        if (banks[i] < 0) {
            const uint8_t *rom = zx_cart_mapped() ? s_cart.rom :
                                 zx.if1_active ? zx.cfg.if1_rom :
                                 zx.trdos_active ? zx.cfg.trdos : zx.cfg.rom + rom_number() * ZX_ROM_SIZE;
            z80_rd[i] = (uint8_t *)rom;
            z80_wr[i] = s_rom_sink;
            z80_contended[i] = 0;
        } else {
            z80_rd[i] = z80_wr[i] = bank(banks[i]);
            /* 128K: the odd banks wait for the ULA, +3: banks 4-7 */
            z80_contended[i] = zx.plus3 ? banks[i] >= 4 : banks[i] & 1;
        }
    }
}

uint8_t zx_peek(uint16_t address)
{
    return z80_peek(address);
}

/* ---- I/O ---- */

static uint8_t ZX_HOT io_in(uint16_t port, int at)
{
    int t = z80.t + at - 1;             /* the I/O cycle's start */
    if (!zx.plus3) {
        int w = ula_io_contention(port, t);
        z80.wait += w;
        t += w;
    }
    if (!(port & 1)) {
        /* the tape, or without one what the 128's EAR output puts on the
         * pin (the +3 reads 0)
         */
        bool tape = tape_ear();
        bool ear = tape_inserted() ? tape : !zx.plus3 && (zx.ula_out & 0x10);
        return input_rows(port >> 8) | 0xA0 | (ear ? 0x40 : 0);
    }
    uint8_t lo = port & 0xFF;
    if (zx.cfg.if1_rom && !zx.plus3 && (lo & 0x07) == 0x07 && (lo & 0x18) != 0x18) {
        return if1_in(port);
    }
    if (zx.trdos_active && beta_port(port)) {
        return beta_in(port);
    }
    if ((lo & 0xE0) == 0 && input_kempston_present()) {
        return input_kempston() | tape_cd_fire();
    }
    if ((port & 0xC002) == 0xC000) {
        return ay_read();
    }
    if (zx.plus3) {
        if ((port & 0xF002) == 0x2000) {
            return upd765_status();
        }
        if ((port & 0xF002) == 0x3000) {
            return upd765_read();
        }
        return 0xFF;
    }
    return ula_floating_bus(t + 2);
}

static void ZX_HOT io_out(uint16_t port, uint8_t v, int at)
{
    int t = z80.t + at - 1;
    if (!zx.plus3) {
        int w = ula_io_contention(port, t);
        z80.wait += w;
        t += w;
    }
    if (!(port & 1)) {
        ula_border(v & 7, t + 1);
        uint8_t changed = zx.ula_out ^ v;
        zx.ula_out = v;
        if (changed & 0x18) {
            beeper(((v >> 3) & 2) | ((v >> 3) & 1), t + 1);
        }
    }
    if (zx.cfg.if1_rom && !zx.plus3 && (port & 0x07) == 0x07 && (port & 0x18) != 0x18) {
        if1_out(port, v);
        return;
    }
    if (zx.trdos_active && beta_port(port)) {
        beta_out(port, v);
        return;
    }
    bool is_7ffd = zx.plus3 ? (port & 0xC002) == 0x4000 : (port & 0x8002) == 0;
    if (is_7ffd && !(zx.p7ffd & 0x20)) {
        if ((zx.p7ffd ^ v) & 0x08) {
            ula_run(t);                 /* the screen switches from here */
        }
        zx.p7ffd = v;
        mem_update();
    }
    if ((port & 0xC002) == 0xC000) {
        ay_select(v);
    } else if ((port & 0xC002) == 0x8000) {
        ay_write(v);
    }
    if (zx.plus3) {
        if ((port & 0xF002) == 0x1000 && !(zx.p7ffd & 0x20)) {
            zx.p1ffd = v;
            mem_update();
            upd765_motor(v & 0x08);
        } else if ((port & 0xF002) == 0x3000) {
            upd765_write(v);
        }
    }
}

static uint8_t int_ack(void)
{
    return 0xFF;                        /* nothing drives the bus */
}

/* ---- Running ---- */

void zx_reset(void)
{
    z80_reset();
    z80.t = 0;
    zx.p7ffd = zx.cfg.model == ZX_MODEL_48K ? 0x30 : 0;
    zx.p1ffd = 0;
    zx.ula_out = 0;
    /* A Beta 128 with a disk in A: boots TR-DOS, which wants the 48 BASIC
     * ROM behind it
     */
    zx.trdos_active = !zx.plus3 && zx.cfg.trdos && beta_has_disk(0) && !zx_cart_mapped();
    zx.if1_active = false;
    s_mdr.motors = 0;
    s_mdr.ctrl = 0;
    s_mdr.wr_stage = 0;
    if (zx.trdos_active) {
        zx.p7ffd |= 0x10;
    }
    mem_update();
    ula_reset();
    ay_reset();
    upd765_reset();
    upd765_motor(false);
    beta_reset();
    input_reset();
    tape_reset();
}

/* ---- The debugger (emudbg.h) ---- */

static emudbg_cpu_t s_dbg_cpus[] = {
    { .name = "Z80", .arch = &emudbg_arch_z80 },
};

static void dbg_where(char *buf, size_t len)
{
    snprintf(buf, len, "frame %lu, T-state %ld", (unsigned long)zx.frames, (long)z80.t);
}

static void dbg_screen(int *width, int *height)
{
    *width = ZX_SCREEN_WIDTH;
    *height = ZX_SCREEN_HEIGHT;
}

static emudbg_machine_t s_dbg = {
    .cpus = s_dbg_cpus,
    .cpu_count = 1,
    .where = dbg_where,
    .reset = zx_reset,
    .screen = dbg_screen,
    .render_line = zx_render_line_rgb565,
    .type = zx_type,
};

bool zx_init(const zx_config_t *config)
{
    if (config->ram == NULL || config->rom == NULL || config->frame == NULL ||
        config->model >= ZX_MODEL_COUNT) {
        return false;
    }
    if (s_rom_sink == NULL) {
        s_rom_sink = zx_malloc(ZX_ROM_SIZE);
        if (s_rom_sink == NULL) {
            return false;
        }
    }
    uint64_t clock = zx.clock;
    memset(&zx, 0, sizeof(zx));
    zx.cfg = *config;
    zx.clock = clock;
    zx.plus3 = config->model == ZX_MODEL_PLUS3;
    if (zx.plus3) {
        zx.cfg.trdos = NULL;
    }
    zx.int_len = zx.plus3 ? 32 : 36;
    if (!ula_init()) {
        return false;
    }
    static const z80_bus_t bus = { .in = io_in, .out = io_out, .int_ack = int_ack };
    z80_set_bus(&bus);
    upd765_set_creator("esp32zx");
    memset(config->ram, 0, ZX_RAM_SIZE);
    audio_init();
    zx_reset();
    s_dbg.name = zx.plus3 ? "ZX Spectrum +3" :
                 config->model == ZX_MODEL_48K ? "ZX Spectrum 48K" : "ZX Spectrum 128K";
    emudbg_set_machine(&s_dbg);
    return true;
}

/* The ROM's tape routines, if this is the 48K BASIC ROM */
static inline void tape_hooks(uint16_t pc)
{
    if (!zx_basic_rom()) {
        return;
    }
    if (pc == 0x0556) {
        tape_rom_loader();
    } else if (pc == 0x056B) {
        tape_trap_load();
    } else if (pc == 0x04C2) {
        tape_trap_save();
    }
}

void ZX_HOT zx_run_frame(void)
{
    if (zx.reset_pending) {
        zx.reset_pending = false;
        zx_reset();
    }
    input_frame();
    ula_frame_start();
    bool beta = zx.cfg.trdos != NULL;
    bool if1 = zx.cfg.if1_rom != NULL && !zx.plus3 && !zx_cart_mapped();
    while (z80.t < ZX_FRAME_T) {
        z80.int_line = z80.t < zx.int_len;
        uint16_t pc = z80.pc.w;
        if (beta && !zx.if1_active) {
            if (zx.trdos_active) {
                if (pc >= 0x4000) {
                    zx.trdos_active = false;
                    mem_update();
                }
            } else if ((pc & 0xFF00) == 0x3D00 && zx_basic_rom()) {
                zx.trdos_active = true;
                mem_update();
            }
        }
        if (pc < 0x0600 && (pc == 0x0556 || pc == 0x056B || pc == 0x04C2)) {
            tape_hooks(pc);
        }
        if (z80.halted && !z80.int_line) {
            /* nothing happens until the next interrupt: skip to it */
            int n = (ZX_FRAME_T - z80.t + 3) / 4;
            z80.r = (z80.r & 0x80) | ((z80.r + n) & 0x7F);
            z80.t += n * 4;
        } else {
            z80.t += z80_step();
            if (if1) {
                if (!zx.if1_active && !zx.trdos_active && zx_basic_rom() && (pc == 0x0008 || pc == 0x1708)) {
                    zx.if1_active = true;
                    mem_update();
                } else if (zx.if1_active && pc == 0x0700) {
                    zx.if1_active = false;
                    mem_update();
                }
            }
        }
        if (z80.t >= ula_next_t) {
            ula_run(z80.t);
        }
    }
    ula_frame_end();
    audio_frame_end();
    tape_frame_end();
    upd765_frame();
    beta_frame();
    z80.t -= ZX_FRAME_T;
    zx.clock += ZX_FRAME_T;
    zx.frames++;
}

void zx_get_status(zx_status_t *s)
{
    s->frames = zx.frames;
    s->pc = z80.pc.w;
    s->port_7ffd = zx.p7ffd;
    s->port_1ffd = zx.p1ffd;
    s->border = zx.ula_out & 7;
    s->trdos = zx.trdos_active;
    /* for the web page: plain copies (the emulation runs meanwhile) */
    s->im = z80.im;
    s->i = z80.i;
    s->ei = z80.iff1;
    s->beeper = audio_beeper_changes();
}

void zx_screen_colours(uint16_t *colours, unsigned *flashing)
{
    const uint8_t *attr = zx.cfg.ram + ((zx.p7ffd & 0x08) ? 7 : 5) * 0x4000 + 0x1800;
    uint16_t used = 0;
    unsigned flash = 0;
    for (int n = 0; n < 768; n++) {
        uint8_t a = attr[n];
        unsigned bright = (a >> 3) & 8;
        unsigned ink = (a & 7) | bright, paper = ((a >> 3) & 7) | bright;
        used |= (1u << (ink == 8 ? 0 : ink)) | (1u << (paper == 8 ? 0 : paper));
        flash += a >> 7;
    }
    *colours = used;
    *flashing = flash;
}

zx_model_t zx_model(void)
{
    return zx.cfg.model;
}
