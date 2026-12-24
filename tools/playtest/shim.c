// Thin C layer over libmgba so playtest.py can drive a GBA core headlessly.
#include <mgba/flags.h>
#include <mgba/core/core.h>
#include <mgba/core/log.h>
#include <mgba/core/serialize.h>
#include <mgba-util/vfs.h>
#include <fcntl.h>
#include <stdlib.h>

#define STATE_FLAGS (SAVESTATE_SAVEDATA | SAVESTATE_RTC)

static color_t sPixels[240 * 160];

static void NullLog(struct mLogger *l, int category, enum mLogLevel level, const char *fmt, va_list args)
{
}

static struct mLogger sLogger = { .log = NullLog };

struct mCore *pt_open(const char *rom)
{
    mLogSetDefaultLogger(&sLogger);
    struct mCore *core = mCoreFind(rom);
    if (!core || !core->init(core))
        return NULL;
    mCoreInitConfig(core, NULL);
    core->setVideoBuffer(core, sPixels, 240);
    core->setAudioBufferSize(core, 1024);
    struct VFile *vf = VFileOpen(rom, O_RDONLY);
    if (!vf || !core->loadROM(core, vf))
        return NULL;
    // Back the cartridge flash with memory only; never touch .sav files implicitly.
    core->loadTemporarySave(core, VFileMemChunk(NULL, 0));
    core->reset(core);
    return core;
}

bool pt_load_sav(struct mCore *core, const char *path)
{
    struct VFile *vf = VFileOpen(path, O_RDONLY);
    if (!vf)
        return false;
    size_t size = vf->size(vf);
    void *buf = malloc(size);
    bool ok = vf->read(vf, buf, size) == (ssize_t)size && core->savedataRestore(core, buf, size, true);
    free(buf);
    vf->close(vf);
    core->reset(core);
    return ok;
}

bool pt_write_sav(struct mCore *core, const char *path)
{
    void *sram = NULL;
    size_t size = core->savedataClone(core, &sram);
    struct VFile *vf = size ? VFileOpen(path, O_CREAT | O_TRUNC | O_WRONLY) : NULL;
    bool ok = vf && vf->write(vf, sram, size) == (ssize_t)size;
    if (vf)
        vf->close(vf);
    free(sram);
    return ok;
}

void pt_run(struct mCore *core, uint32_t keys, int frames)
{
    core->setKeys(core, keys);
    while (frames-- > 0)
        core->runFrame(core);
}

void pt_read(struct mCore *core, uint32_t addr, uint8_t *out, int len)
{
    for (int i = 0; i < len; i++)
        out[i] = core->busRead8(core, addr + i);
}

const void *pt_pixels(void)
{
    return sPixels;
}

bool pt_save_state(struct mCore *core, const char *path)
{
    struct VFile *vf = VFileOpen(path, O_CREAT | O_TRUNC | O_RDWR);
    bool ok = vf && mCoreSaveStateNamed(core, vf, STATE_FLAGS);
    if (vf)
        vf->close(vf);
    return ok;
}

bool pt_load_state(struct mCore *core, const char *path)
{
    struct VFile *vf = VFileOpen(path, O_RDONLY);
    bool ok = vf && mCoreLoadStateNamed(core, vf, STATE_FLAGS);
    // Right after a reset the CPU is in ARM mode, and mGBA restores a THUMB state one instruction too early,
    // so that instruction runs twice. The first load sets the mode, the second one restores the state exactly.
    ok = ok && vf->seek(vf, 0, SEEK_SET) == 0 && mCoreLoadStateNamed(core, vf, STATE_FLAGS);
    if (vf)
        vf->close(vf);
    return ok;
}

#include <mgba/internal/arm/arm.h>

// The program counter, to see where a hung game is looping.
uint32_t pt_pc(struct mCore *core)
{
    return ((struct ARMCore *)core->cpu)->gprs[ARM_PC];
}
