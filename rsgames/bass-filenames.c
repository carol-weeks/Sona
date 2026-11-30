/* bass-filenames.c: a stand-in for libbass.so for RS Games on Linux.
 *
 * RS Games' sound_lib hands BASS file names as wide (wchar_t) text with
 * the BASS_UNICODE flag, as on Windows. BASS on Linux reads file names as
 * UTF-8, so it only sees "/", and every sound and the music load as
 * nothing. This library takes libbass.so's place: every BASS function is
 * passed straight through to the real BASS (libbass-real.so, next to this
 * file), except the three that open files, which first turn a wide file
 * name into UTF-8 and clear BASS_UNICODE.
 *
 * The pass-through functions are made at build time from the list of
 * functions the real libbass.so has (see rsgames.nix).
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>
#include <libgen.h>
#include <limits.h>

#define BASS_UNICODE 0x80000000u
typedef uint32_t DWORD;
typedef uint64_t QWORD;
typedef int BOOL;

void *sona_bass_real;

static void *real(const char *name) {
	return sona_bass_real ? dlsym(sona_bass_real, name) : NULL;
}

/* Wide (UTF-32 on Linux) text to UTF-8, in a buffer the caller frees. */
static char *utf8(const wchar_t *w) {
	size_t n = wcslen(w);
	char *out = malloc(n * 4 + 1), *p = out;
	if (!out) return NULL;
	for (size_t i = 0; i < n; i++) {
		uint32_t c = (uint32_t)w[i];
		if (c < 0x80) *p++ = c;
		else if (c < 0x800) { *p++ = 0xC0 | (c >> 6); *p++ = 0x80 | (c & 0x3F); }
		else if (c < 0x10000) { *p++ = 0xE0 | (c >> 12); *p++ = 0x80 | ((c >> 6) & 0x3F); *p++ = 0x80 | (c & 0x3F); }
		else { *p++ = 0xF0 | (c >> 18); *p++ = 0x80 | ((c >> 12) & 0x3F); *p++ = 0x80 | ((c >> 6) & 0x3F); *p++ = 0x80 | (c & 0x3F); }
	}
	*p = 0;
	return out;
}

DWORD BASS_StreamCreateFile(BOOL mem, const void *file, QWORD offset, QWORD length, DWORD flags) {
	DWORD (*f)(BOOL, const void *, QWORD, QWORD, DWORD) = real("BASS_StreamCreateFile");
	if (!mem && file && (flags & BASS_UNICODE)) {
		char *name = utf8(file);
		DWORD h = f(mem, name, offset, length, flags & ~BASS_UNICODE);
		free(name);
		return h;
	}
	return f(mem, file, offset, length, flags);
}

DWORD BASS_SampleLoad(BOOL mem, const void *file, QWORD offset, DWORD length, DWORD max, DWORD flags) {
	DWORD (*f)(BOOL, const void *, QWORD, DWORD, DWORD, DWORD) = real("BASS_SampleLoad");
	if (!mem && file && (flags & BASS_UNICODE)) {
		char *name = utf8(file);
		DWORD h = f(mem, name, offset, length, max, flags & ~BASS_UNICODE);
		free(name);
		return h;
	}
	return f(mem, file, offset, length, max, flags);
}

DWORD BASS_MusicLoad(BOOL mem, const void *file, QWORD offset, DWORD length, DWORD flags, DWORD freq) {
	DWORD (*f)(BOOL, const void *, QWORD, DWORD, DWORD, DWORD) = real("BASS_MusicLoad");
	if (!mem && file && (flags & BASS_UNICODE)) {
		char *name = utf8(file);
		DWORD h = f(mem, name, offset, length, flags & ~BASS_UNICODE, freq);
		free(name);
		return h;
	}
	return f(mem, file, offset, length, flags, freq);
}

/* Load the real BASS from the folder this library is in. */
__attribute__((constructor)) static void load_real(void) {
	Dl_info info;
	char path[PATH_MAX];
	if (!dladdr((void *)load_real, &info) || !info.dli_fname) return;
	strncpy(path, info.dli_fname, sizeof path - 1);
	path[sizeof path - 1] = 0;
	char *dir = dirname(path);
	char full[PATH_MAX];
	strncpy(full, dir, sizeof full - 32);
	full[sizeof full - 32] = 0;
	strcat(full, "/libbass-real.so");
	sona_bass_real = dlopen(full, RTLD_NOW | RTLD_LOCAL);
	extern void sona_bass_resolve(void);
	sona_bass_resolve();
}
