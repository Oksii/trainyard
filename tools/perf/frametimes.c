/* Frame times of a GL or Vulkan client, one line of microseconds per frame.
 *
 *   gcc -O2 -shared -fPIC -o frametimes.so frametimes.c -ldl
 *   FRAMETIMES=out.txt LD_PRELOAD=./frametimes.so ./etl.x86_64 ...
 *
 * SDL finds the swap and vkGetInstanceProcAddr with dlsym, so dlsym is what is
 * wrapped. In GL each swap waits for the frame before it to finish on the GPU:
 * a frame's time is then the slower of the CPU's and the GPU's work, as it is
 * on a screen without vsync. The Vulkan renderer waits on its own fences.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef unsigned int (*swap_t)(void *, void *);
typedef void *(*proc_t)(const char *);
typedef void *(*fence_t)(unsigned, unsigned);
typedef unsigned (*wait_t)(void *, unsigned, unsigned long long);
typedef void (*del_t)(void *);
typedef void *(*dlsym_t)(void *, const char *);

static dlsym_t real_dlsym;
typedef void (*glx_t)(void *, unsigned long);
typedef int (*present_t)(void *, const void *);
typedef void *(*vkproc_t)(void *, const char *);

static swap_t real_swap;
static glx_t real_glx;
static present_t real_present;
static vkproc_t real_iproc, real_dproc;
static proc_t real_proc;
static FILE *out;

static void stamp(void)
{
    static long long before;
    struct timespec t;
    long long now;

    clock_gettime(CLOCK_MONOTONIC, &t);
    now = t.tv_sec * 1000000LL + t.tv_nsec / 1000;
    if (!out && getenv("FRAMETIMES"))
        out = fopen(getenv("FRAMETIMES"), "w");
    if (out && before)
        fprintf(out, "%lld\n", now - before);
    before = now;
}

static void settle(void)
{
    static fence_t fence;
    static wait_t wait;
    static del_t del;
    static void *last;

    if (!fence && real_proc) {
        fence = (fence_t)real_proc("glFenceSync");
        wait = (wait_t)real_proc("glClientWaitSync");
        del = (del_t)real_proc("glDeleteSync");
    }
    if (fence && wait && del) {
        void *mine = fence(0x9117, 0);            /* GL_SYNC_GPU_COMMANDS_COMPLETE */
        if (last) {
            wait(last, 1, 1000000000ULL);         /* GL_SYNC_FLUSH_COMMANDS_BIT */
            del(last);
        }
        last = mine;
    }
}

static unsigned int swap(void *display, void *surface)
{
    settle();
    unsigned int ok = real_swap(display, surface);
    stamp();
    return ok;
}

static void glx(void *display, unsigned long drawable)
{
    settle();
    real_glx(display, drawable);
    stamp();
}

static int present(void *queue, const void *info)
{
    int r = real_present(queue, info);
    stamp();
    return r;
}

/* The renderer draws into its own framebuffer: log the antialiasing it asks for. */
typedef void (*storage_t)(unsigned, int, unsigned, int, int);
static storage_t real_storage, real_storage_ext;

static void storage(unsigned target, int samples, unsigned format, int w, int h)
{
    fprintf(stderr, "frametimes: GL framebuffer %dx%d, %d samples\n", w, h, samples);
    (real_storage ? real_storage : real_storage_ext)(target, samples, format, w, h);
}

static void *wrap(const char *name, void *p);

static void *iproc(void *instance, const char *name) { return wrap(name, real_iproc(instance, name)); }
static void *dproc(void *device, const char *name) { return wrap(name, real_dproc(device, name)); }
static void *proc(const char *name) { return wrap(name, real_proc(name)); }

static void *wrap(const char *name, void *p)
{
    if (!p)
        return p;
#define HOOK(symbol, slot, type, mine) \
    if (!strcmp(name, symbol)) { slot = (type)p; return (void *)mine; }
    HOOK("eglSwapBuffers", real_swap, swap_t, swap)
    HOOK("glXSwapBuffers", real_glx, glx_t, glx)
    HOOK("eglGetProcAddress", real_proc, proc_t, proc)
    HOOK("glXGetProcAddressARB", real_proc, proc_t, proc)
    HOOK("glXGetProcAddress", real_proc, proc_t, proc)
    HOOK("glRenderbufferStorageMultisample", real_storage, storage_t, storage)
    HOOK("glRenderbufferStorageMultisampleEXT", real_storage_ext, storage_t, storage)
    HOOK("vkQueuePresentKHR", real_present, present_t, present)
    HOOK("vkGetInstanceProcAddr", real_iproc, vkproc_t, iproc)
    HOOK("vkGetDeviceProcAddr", real_dproc, vkproc_t, dproc)
    return p;
}

void *dlsym(void *handle, const char *name)
{
    if (!real_dlsym)
        real_dlsym = (dlsym_t)dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.2.5");
    return wrap(name, real_dlsym(handle, name));
}

/* The GL renderer's extension loader is linked to these directly. */
static void *direct(const char *name)
{
    static proc_t next;
    if (!next)
        next = (proc_t)dlsym(RTLD_NEXT, "glXGetProcAddressARB");
    return next ? next(name) : NULL;
}

void *glXGetProcAddressARB(const char *name) { return direct(name); }
void *glXGetProcAddress(const char *name) { return direct(name); }
