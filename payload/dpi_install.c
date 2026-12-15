/*
 * dpi_install.c - payload for the GoldHEN BinLoader (port 9090) that:
 *   - installs a PKG already on the console disk (via BGFT ByStorage),
 *   - uninstalls apps via the official API (sceAppInstUtilAppUnInstall),
 *   - abre apps (sceSystemServiceLaunchApp).
 *
 * Based on the Direct Package Installer payload (marcussacana, GPL-3.0) and on
 * fluxo do ItemzFlow (LightningMods, GPL-3.0). Log em /data/mcp_payload.log
 * (legivel via FTP) + notificacoes na TV.
 *
 * Modes (via -D at compile time, one at a time):
 *   -DPKG_INSTALL_PATH='"/data/pkg/x.pkg"'  installs that pkg (with -DPKG_REINSTALL
 *                                           uninstalls first IF the app already exists;
 *                                           missing app = clean install, without
 *                                           calling uninstall - see AppExists below)
 *   -DPKG_UNINSTALL_TID='"BREW00083"'       uninstall only (no PKG_INSTALL_PATH);
 *                                           missing app becomes a no-op with a clear log
 *   -DPKG_LAUNCH_TID='"BREW00083"'          launches the app only. The resolved user_id follows
 *                                           the foreground -> login_list chain ->
 *                                           initial -> fallback 0x10000000, sempre
 *                                           logged with provenance (user_source)
 *                                           in /data/mcp_payload.log; check_flag=0
 *                                           (Flag_None — with 2 the app comes up in
 *                                           background e o pad morre) e, best-effort
 *                                           por nome no handle common:
 *                                           sceLncUtilInitialize before launch,
 *                                           sceLncUtilSetAppFocus after success, and
 *                                           preference for sceLncUtilLaunchApp if it
 *                                           resolves after Initialize (etaHEN
 *                                           etaHEN pattern); otherwise sceSystemServiceLaunchApp.
 *                                           TODO rodada 2: offset/NID se os nomes
 *                                           LncUtil do not resolve (see launch block)
 *   -DPKG_PROBE_LAUNCH                      probes symbols + the same user
 *                                           resolution chain (launches nothing)
 *
 * Compilation (WSL/Linux, gcc + binutils):
 *   gcc -g -mcmodel=small -isystem freebsd-headers -I ps4-libjbc -nostdinc \
 *       -nostdlib -fno-stack-protector -static lib/lib.a dpi_install.c \
 *       ps4-libjbc/*.c -Wl,-gc-sections -o payload.elf -fPIE -ffreestanding \
 *       -DPKG_INSTALL_PATH='"/data/pkg/x.pkg"' [-DPKG_REINSTALL]
 */

#include <stddef.h>
#include <sys/mman.h>

#include "jailbreak.h"

/* NOTE: PKG_LAUNCH_TID and PKG_INSTALL_PATH intentionally have no default (#ifndef) by
 * design: the #ifdef blocks must be false when build.sh does not
 * pass the define. */

#ifndef PKG_UNINSTALL_TID
#define PKG_UNINSTALL_TID ""
#endif

/* TID read from the pkg header by the MCP (source of truth for reinstall/retry) */
#ifndef PKG_TID
#define PKG_TID ""
#endif

/* Rodada 2b-prep: offsets LncUtil relativos a sceSystemServiceLaunchApp,
 * derived on the server (server._lncutil_rel_offsets) and passed via env
 * to build.sh. Without env: sentinel -1 (unavailable) and nothing changes. No new
 * new call uses these values in this round (probe only validates
 * candidates); 2c is the one that calls, with fallback. */
#ifndef MCP_LNC_INIT_OFF
#define MCP_LNC_INIT_OFF (-1)
#endif
#ifndef MCP_LNC_LAUNCH_OFF
#define MCP_LNC_LAUNCH_OFF (-1)
#endif
#ifndef MCP_LNC_FOCUS_OFF
#define MCP_LNC_FOCUS_OFF (-1)
#endif
#ifndef MCP_LNC_START_OFF
#define MCP_LNC_START_OFF (-1)
#endif
#ifndef MCP_LNC_SETCTRL_OFF
#define MCP_LNC_SETCTRL_OFF (-1)
#endif
#ifndef MCP_LNC_SETPERM_OFF
#define MCP_LNC_SETPERM_OFF (-1)
#endif
#ifndef MCP_LNC_KILLAPP_OFF
#define MCP_LNC_KILLAPP_OFF (-1)
#endif

#ifdef PKG_LAUNCH_TID
#define LAUNCH_MODE 1
#else
#define LAUNCH_MODE 0
#endif

#ifdef PKG_KILL
#define KILL_MODE 1
#else
#define KILL_MODE 0
#endif

#ifdef PKG_PROGRESS
#define PROGRESS_MODE 1
#else
#define PROGRESS_MODE 0
#endif

#ifdef PKG_PROBE_LAUNCH
#define PROBE_MODE 1
#else
#define PROBE_MODE 0
#endif

#ifdef PKG_INSTALL_PATH
#define INSTALL_MODE 1
#else
#define INSTALL_MODE 0
#endif

/* ---- modulo BGFT/AppInstUtil ------------------------------------------- */

enum bgft_task_option_t {
	BGFT_TASK_OPTION_NONE = 0x0,
	BGFT_TASK_OPTION_INVISIBLE = 0x2,
	BGFT_TASK_OPTION_DISABLE_CDN_QUERY_PARAM = 0x10000,
};

struct bgft_download_param {
	int user_id;
	int entitlement_type;
	const char* id;
	const char* content_url;
	const char* content_ex_url;
	const char* content_name;
	const char* icon_path;
	const char* sku_id;
	enum bgft_task_option_t option;
	const char* playgo_scenario_id;
	const char* release_date;
	const char* package_type;
	const char* package_sub_type;
	unsigned long package_size;
};

struct bgft_download_param_ex {
	struct bgft_download_param param;
	unsigned int slot;
};

struct bgft_init_params {
	void* mem;
	unsigned long size;
};

struct OrbisUserServiceInitializeParams {
	unsigned int priority;
};

/* Logged-in user list (sceUserServiceGetLoginUserIdList); invalid = -1.
 * ORBIS_USER_SERVICE_USER_ID_INVALID */
#define ORBIS_USER_SERVICE_USER_ID_INVALID (-1)
struct OrbisUserServiceLoginUserIdList {
	int user_id[4];
};

/* Parametros do sceLncUtilLaunchApp E do sceSystemServiceLaunchApp.
 * Confirmado no SDK (orbis/_types/sys_service.h) e no writeup do daemon:
 * both receive LncAppParam with u32 sz at 0x00. */
struct lnc_app_param {
	unsigned int sz;
	unsigned int user_id;
	unsigned int app_opt;
	unsigned long crash_report;
	unsigned int check_flag;
};

#define BGFT_INVALID_TASK_ID (-1)
#define ORBIS_KERNEL_PRIO_FIFO_NORMAL 0x2BC

#define BGFT_ERROR_ALREADY_INSTALLED 0x80990088
#define BGFT_ERROR_ALREADY_IN_QUEUE 0x80990086

/* ---- utilidades ---------------------------------------------------------- */

void* dlopen(const char*, int);
void* dlsym(void*, const char*);

void* memset(void* d, int c, unsigned long n) {
	unsigned char* p = (unsigned char*)d;
	while (n--) {
		*p++ = (unsigned char)c;
	}
	return d;
}

static int mcp_strlen(const char* s) {
	int n = 0;
	while (s[n]) {
		n++;
	}
	return n;
}

extern int open(const char*, int, ...);
extern int statfs(const char*, void*);

struct my_ts { long tv_sec; long tv_nsec; };

extern int clock_gettime(int, struct my_ts*);

static void log_line(const char* msg) {
	int fd = open("/data/mcp_payload.log", 0x0001 | 0x0008 | 0x0200 /*W|APPEND|CREAT*/, 0666);
	if (fd < 0) {
		return;
	}
	write(fd, msg, mcp_strlen(msg));
	write(fd, "\n", 1);
	close(fd);
}

static void hex32(int value, char* out) {
	const char* hexd = "0123456789ABCDEF";
	out[0] = '0';
	out[1] = 'x';
	for (int i = 0; i < 8; i++) {
		out[2 + i] = hexd[(value >> (28 - i * 4)) & 0xF];
	}
	out[10] = 0;
}

static void log_hex(const char* prefix, int value) {
	char msg[0x80];
	char code[12];
	char* p = msg;
	while (*prefix && p < msg + sizeof(msg) - 1) *p++ = *prefix++;
	hex32(value, code);
	const char* q = code;
	while (*q && p < msg + sizeof(msg) - 1) *p++ = *q++;
	*p = 0;
	log_line(msg);
}

/* Logs the final launch user resolution with provenance, e.g.:
 * "MCP: LaunchApp user_id=0x10000000 user_source=foreground". O server.py
 * parses user_id/user_source from this line into payload_log. */
static void log_user_resolution(int uid, const char* source) {
	char msg[0xA0];
	char code[12];
	char* p = msg;
	const char* pre = "MCP: LaunchApp user_id=";
	const char* sep = " user_source=";
	while (*pre && p < msg + sizeof(msg) - 1) *p++ = *pre++;
	hex32(uid, code);
	const char* q = code;
	while (*q && p < msg + sizeof(msg) - 1) *p++ = *q++;
	while (*sep && p < msg + sizeof(msg) - 1) *p++ = *sep++;
	while (*source && p < msg + sizeof(msg) - 1) *p++ = *source++;
	*p = 0;
	log_line(msg);
}

struct mcp_module_segment {
	unsigned long long addr;
	unsigned int size;
	unsigned int flags;
};

struct mcp_module_info_ex {
	unsigned long st_size;
	char name[256];
	int id;
	unsigned int tls_index;
	unsigned long long tls_init_addr;
	unsigned int tls_init_size;
	unsigned int tls_size;
	unsigned int tls_offset;
	unsigned int tls_align;
	unsigned long long init_proc_addr;
	unsigned long long fini_proc_addr;
	unsigned long long reserved1;
	unsigned long long reserved2;
	unsigned long long eh_frame_hdr_addr;
	unsigned long long eh_frame_addr;
	unsigned int eh_frame_hdr_size;
	unsigned int eh_frame_size;
	struct mcp_module_segment segments[4];
	unsigned int segment_count;
	unsigned int ref_count;
};

extern int dynlib_get_info_ex(int, int, struct mcp_module_info_ex*);

#if LAUNCH_MODE || PROBE_MODE
/* LncUtil candidate by control-relative offset (rounds 2b-prep/2c):
 * cand = ctrl + off; in_segment via dynlib_get_info_ex (ranges
 * reported). Returns cand (0 if off<0 or ctrl==0). */
static unsigned long long mcp_lnc_cand(struct mcp_module_info_ex* mi, int getinfo_ok,
				       unsigned long long ctrl, long long off, int* in_seg_out) {
	*in_seg_out = 0;
	if (!ctrl || off < 0) {
		return 0;
	}
	unsigned long long cand = ctrl + (unsigned long long)off;
	if (getinfo_ok && mi) {
		for (int si = 0; si < (int)mi->segment_count && si < 4; si++) {
			unsigned long long lo = mi->segments[si].addr;
			unsigned long long hi = lo + mi->segments[si].size;
			if (cand >= lo && cand + 16 <= hi) {
				*in_seg_out = 1;
				break;
			}
		}
	}
	return cand;
}

/* Minimum plausibility of the first 16 bytes at cand (only call with
 * in_segment=1): not all zero, not all 0xCC, useful first byte. */
static int mcp_lnc_plausible(unsigned long long cand) {
	if (!cand) {
		return 0;
	}
	int allzero = 1, allcc = 1;
	for (int i = 0; i < 16; i++) {
		unsigned char b = *(volatile unsigned char*)(cand + i);
		if (b != 0x00) {
			allzero = 0;
		}
		if (b != 0xCC) {
			allcc = 0;
		}
		if (i == 0 && (b == 0x00 || b == 0xCC)) {
			return 0;
		}
	}
	return !allzero && !allcc;
}
#endif /* LAUNCH_MODE || PROBE_MODE */

#if PROBE_MODE
/* ---- NID resolver by parsing the module file (round 2a) ----------
 * Method: parse the libSceSystemService.sprx FILE via open/lseek/read
 * (stubs confirmed in payload/lib/syscalls.s: lseek=478, read=3), instead of
 * scanning the loaded module memory — no unvalidated pointers touched.
 * Format: ELF64 -> phdrs -> PT_DYNAMIC -> SCE tags (values from
 * shadPS4 src/core/loader/elf.h: DT_SCE_SYMTAB=0x61000039,
 * DT_SCE_STRTAB=0x61000035, DT_SCE_STRSZ=0x61000037,
 * DT_SCE_SYMTABSZ=0x6100003f; PT_SCE_DYNLIBDATA=0x61000000).
 * NOTE (measured on hardware): the payload open() sees the file as a
 * SELF (magic 0x1D3D154F, ~121KB), enquanto o FTP apresenta o ELF
 * decrypted (~332KB). So the parser handles both formats:
 *  - Plain ELF: ELF offsets are direct in the file.
 *  - SELF: ehdr/phdrs are read DIRECTLY from the file (contiguous after the
 *    headers); segment data is translated through the SELF segment
 *    segmentos do SELF espelhando shadPS4 Elf::TryLoadSegment
 *    (segmento "blocked" flags&0x800, id=(flags>>20)&0xFFF indexa o
 *    phdr; file = seg.file_offset + (rel - phdr.p_offset), with
 *    segment and file bounds checked).
 * SCE tag values may be relative to the DYNLIBDATA segment
 * or absolute in the ELF: both candidates are tried and only the
 * that passes the structural validations (hard bounds everywhere:
 * file/table sizes, sym[0] null, strtab[0]==0, at least
 * one NID-like name in the first 64 entries). Any failure in a
 * sanity check -> everything 0 with the reason logged; NEVER guess an address.
 * Nome na strtab: 11 chars do NID + '#' (formato "<nid>#<lib>#<mod>").
 * Runtime address of a target = base + st_value, where base is DERIVED from the
 * simbolo-controle: base = addr_dlsym("sceSystemServiceLaunchApp") -
 * st_value(controle na tabela). NADA e chamado aqui. */
extern long long lseek(int, long long, int);

#define MCP_DT_NULL 0LL
#define MCP_DT_SCE_STRTAB 0x61000035LL
#define MCP_DT_SCE_STRSZ 0x61000037LL
#define MCP_DT_SCE_SYMTAB 0x61000039LL
#define MCP_DT_SCE_SYMTABSZ 0x6100003fLL
#define MCP_PT_DYNAMIC 2u
#define MCP_PT_SCE_DYNLIBDATA 0x61000000u

struct mcp_nid_mod {
	unsigned long long file_size;
	unsigned long long elf_off;
	unsigned long long symtab_off; /* offsets ELF-relativos */
	unsigned long long strtab_off;
	unsigned long long strsz;
	unsigned long long symtabsz;
	unsigned long long sym_count;
	int mode; /* 1=DYNLIBDATA-segment-relative, 2=absolute in the ELF */
	int is_self;
	int seg_count;
	unsigned long long seg_id[16];
	unsigned long long seg_foff[16];
	unsigned long long seg_fsz[16];
	int seg_blocked[16];
	int phdr_count;
	unsigned long long phdr_off[32];
	unsigned long long phdr_filesz[32];
	unsigned int phdr_type[32];
	unsigned long long phdr_vaddr[32];
};

static void log_hex64(const char* prefix, unsigned long long value) {
	char msg[0x80];
	char* p = msg;
	while (*prefix && p < msg + sizeof(msg) - 20) *p++ = *prefix++;
	*p++ = '0';
	*p++ = 'x';
	const char* hexd = "0123456789ABCDEF";
	for (int i = 15; i >= 0; i--) {
		*p++ = hexd[(value >> (i * 4)) & 0xF];
	}
	*p = 0;
	log_line(msg);
}

static int mcp_read_at(int fd, unsigned long long off, void* buf, unsigned long n) {
	if (lseek(fd, (long long)off, 0) < 0) {
		return -1;
	}
	unsigned char* dst = (unsigned char*)buf;
	unsigned long got = 0;
	while (got < n) {
		long r = read(fd, dst + got, n - got);
		if (r <= 0) {
			return -1;
		}
		got += (unsigned long)r;
	}
	return 0;
}

/* Reads n bytes at (ELF-relative offset rel), translating SELF when needed
 * (mirror of shadPS4 TryLoadSegment). Plain ELF: direct at elf_off+rel. */
static int mcp_read_at_elf(int fd, struct mcp_nid_mod* m, unsigned long long rel,
			   void* buf, unsigned long n) {
	if (!m->is_self) {
		return mcp_read_at(fd, m->elf_off + rel, buf, n);
	}
	for (int i = 0; i < m->seg_count; i++) {
		if (!m->seg_blocked[i]) {
			continue;
		}
		unsigned long long id = m->seg_id[i];
		if (id >= (unsigned long long)m->phdr_count) {
			continue;
		}
		unsigned long long po = m->phdr_off[id];
		unsigned long long pf = m->phdr_filesz[id];
		if (rel < po || rel - po >= pf) {
			continue;
		}
		unsigned long long off = rel - po;
		if ((unsigned long long)n > pf - off) {
			return -1;
		}
		unsigned long long fo = m->seg_foff[i];
		if (fo > m->file_size || off > m->file_size - fo ||
		    (unsigned long long)n > m->file_size - fo - off) {
			return -1;
		}
		return mcp_read_at(fd, fo + off, buf, n);
	}
	/* Fallback: contiguous ELF image after the SELF headers (alternative
	 * alternative storage layout). Bounded by the file size;
	 * structure; candidate validation blocks out-of-structure reads. */
	if (rel <= m->file_size) {
		return mcp_read_at(fd, m->elf_off + rel, buf, n);
	}
	return -1;
}

static unsigned long long mcp_u16(const unsigned char* b) {
	return (unsigned long long)b[0] | ((unsigned long long)b[1] << 8);
}

static unsigned long long mcp_u32(const unsigned char* b) {
	return (unsigned long long)b[0] | ((unsigned long long)b[1] << 8) |
		((unsigned long long)b[2] << 16) | ((unsigned long long)b[3] << 24);
}

static unsigned long long mcp_u64(const unsigned char* b) {
	return mcp_u32(b) | (mcp_u32(b + 4) << 32);
}

static int mcp_nid_candidate_ok(int fd, struct mcp_nid_mod* m,
				unsigned long long sym_off, unsigned long long str_off) {
	if (!sym_off || !str_off) {
		return 0;
	}
	if (m->symtabsz == 0 || m->strsz == 0) {
		return 0;
	}
	unsigned char hdr[24];
	if (mcp_read_at_elf(fd, m, sym_off, hdr, 24) != 0) {
		return 0;
	}
	for (int i = 0; i < 24; i++) {
		if (hdr[i]) {
			return 0; /* sym[0] must be all zero (STN_UNDEF) */
		}
	}
	unsigned char c0 = 1;
	if (mcp_read_at_elf(fd, m, str_off, &c0, 1) != 0 || c0 != 0) {
		return 0;
	}
	unsigned long long lim = m->sym_count < 64 ? m->sym_count : 64;
	for (unsigned long long i = 1; i < lim; i++) {
		unsigned char sym[24];
		if (mcp_read_at_elf(fd, m, sym_off + i * 24, sym, 24) != 0) {
			return 0;
		}
		unsigned long long name_off = mcp_u32(sym);
		if (!name_off || name_off + 12 > m->strsz) {
			continue;
		}
		unsigned char nm[12];
		if (mcp_read_at_elf(fd, m, str_off + name_off, nm, 12) != 0) {
			continue;
		}
		if (nm[11] == '#') {
			return 1;
		}
	}
	return 0;
}

/* Structural parse; returns 0 ok or a negative reason code:
 * -1 read/size, -2 bad magic/class, -3 phdrs out of bounds,
 * -4 no PT_DYNAMIC, -5 missing SCE tags, -6 invalid sizes,
 * -7 no candidate (segment-relative/absolute) validated. */
static int mcp_nid_parse(int fd, struct mcp_nid_mod* m) {
	memset(m, 0, sizeof(*m));
	long long fsize = lseek(fd, 0, 2);
	if (fsize <= 64) {
		return -1;
	}
	m->file_size = (unsigned long long)fsize;
	log_hex64("MCP: probe NID fsize=", (unsigned long long)fsize);
	unsigned char idb[64];
	if (mcp_read_at(fd, 0, idb, 64) != 0) {
		log_hex("MCP: probe NID rd0_rc=", -101);
		return -1;
	}
	log_hex("MCP: probe NID magic0=", (int)mcp_u32(idb));
	log_hex("MCP: probe NID class_data=", (int)idb[4] | ((int)idb[5] << 8));
	unsigned long long elf_off = 0;
	if (idb[0] == 0x7F && idb[1] == 'E' && idb[2] == 'L' && idb[3] == 'F') {
		m->is_self = 0;
	} else if (idb[0] == 0x4F && idb[1] == 0x15 && idb[2] == 0x3D && idb[3] == 0x1D) {
		/* SELF: segmentos comecam em +32 (32B cada); ELF header vem
		 * right after the segment headers (or at header_size).
		 * We probe the candidates and scan the start of the file. */
		m->is_self = 1;
		unsigned long long seg_count = mcp_u16(idb + 24);
		if (seg_count == 0 || seg_count > 16) {
			return -2;
		}
		m->seg_count = (int)seg_count;
		for (unsigned long long i = 0; i < seg_count; i++) {
			unsigned char sh[32];
			if (mcp_read_at(fd, 32 + i * 32, sh, 32) != 0) {
				return -1;
			}
			unsigned long long flags = mcp_u64(sh);
			m->seg_id[i] = (flags >> 20) & 0xFFF;
			m->seg_blocked[i] = (flags & 0x800) != 0;
			m->seg_foff[i] = mcp_u64(sh + 8);
			m->seg_fsz[i] = mcp_u64(sh + 16);
		}
		unsigned long long cands[3];
		cands[0] = mcp_u16(idb + 12);
		cands[1] = 32 + seg_count * 32;
		cands[2] = 32;
		int found = 0;
		for (int ci = 0; ci < 3 && !found; ci++) {
			unsigned long long c = cands[ci];
			if (!c || c + 6 > m->file_size) {
				continue;
			}
			unsigned char t[6];
			if (mcp_read_at(fd, c, t, 6) == 0 && t[0] == 0x7F && t[1] == 'E' &&
			    t[2] == 'L' && t[3] == 'F' && t[4] == 2 && t[5] == 1) {
				elf_off = c;
				found = 1;
			}
		}
		for (unsigned long long c = 0; c + 6 <= 8192 && c + 6 <= m->file_size && !found; c += 16) {
			unsigned char t[6];
			if (mcp_read_at(fd, c, t, 6) == 0 && t[0] == 0x7F && t[1] == 'E' &&
			    t[2] == 'L' && t[3] == 'F' && t[4] == 2 && t[5] == 1) {
				elf_off = c;
				found = 1;
			}
		}
		if (!found) {
			return -2;
		}
	} else {
		return -2;
	}
	m->elf_off = elf_off;
	log_hex("MCP: probe NID elf_off=", (int)elf_off);
	if (mcp_read_at(fd, elf_off, idb, 64) != 0) {
		return -1;
	}
	if (idb[4] != 2 || idb[5] != 1) {
		return -2; /* ELFCLASS64 + LSB */
	}
	unsigned long long phoff = mcp_u64(idb + 32);
	unsigned long long phentsize = mcp_u16(idb + 54);
	unsigned long long phnum = mcp_u16(idb + 56);
	if (phentsize < 56 || phentsize > 4096 || phnum == 0 || phnum > 128) {
		return -3;
	}
	if (phoff > m->file_size || phnum * phentsize > m->file_size - phoff ||
	    elf_off + phoff > m->file_size) {
		return -3;
	}
	unsigned long long dyn_off = 0, dyn_filesz = 0, dynlib_off = 0;
	int have_dyn = 0;
	int store_ph = phnum < 32 ? (int)phnum : 32;
	m->phdr_count = store_ph;
	for (unsigned long long i = 0; i < phnum; i++) {
		unsigned char ph[56];
		if (mcp_read_at(fd, elf_off + phoff + i * phentsize, ph, 56) != 0) {
			return -3;
		}
		unsigned int ptype = (unsigned int)mcp_u32(ph);
		if (i < (unsigned long long)store_ph) {
			m->phdr_type[i] = ptype;
			m->phdr_off[i] = mcp_u64(ph + 8);
			m->phdr_vaddr[i] = mcp_u64(ph + 16);
			m->phdr_filesz[i] = mcp_u64(ph + 32);
		}
		if (ptype == MCP_PT_DYNAMIC) {
			dyn_off = mcp_u64(ph + 8);
			dyn_filesz = mcp_u64(ph + 32);
			have_dyn = 1;
		} else if (ptype == MCP_PT_SCE_DYNLIBDATA) {
			dynlib_off = mcp_u64(ph + 8);
		}
	}
	if (!have_dyn) {
		return -4;
	}
	unsigned long long symtab_val = 0, strtab_val = 0, strsz = 0, symtabsz = 0;
	int have_sym = 0, have_str = 0, have_strsz = 0, have_symsz = 0;
	unsigned long long max_entries = dyn_filesz ? dyn_filesz / 16 : 1024;
	if (max_entries > 1024) {
		max_entries = 1024;
	}
	for (unsigned long long i = 0; i < max_entries; i++) {
		unsigned char de[16];
		if (mcp_read_at_elf(fd, m, dyn_off + i * 16, de, 16) != 0) {
			break;
		}
		long long tag = (long long)mcp_u64(de);
		unsigned long long val = mcp_u64(de + 8);
		if (tag == MCP_DT_NULL) {
			break;
		} else if (tag == MCP_DT_SCE_SYMTAB) {
			symtab_val = val; have_sym = 1;
		} else if (tag == MCP_DT_SCE_STRTAB) {
			strtab_val = val; have_str = 1;
		} else if (tag == MCP_DT_SCE_STRSZ) {
			strsz = val; have_strsz = 1;
		} else if (tag == MCP_DT_SCE_SYMTABSZ) {
			symtabsz = val; have_symsz = 1;
		}
	}
	if (!have_sym || !have_str || !have_strsz) {
		return -5;
	}
	if (!have_symsz || symtabsz == 0 || symtabsz % 24 != 0 || symtabsz / 24 > 200000) {
		return -6;
	}
	m->strsz = strsz;
	m->symtabsz = symtabsz;
	m->sym_count = symtabsz / 24;
	/* Tag values are ELF-relative offsets: absolute or
	 * relative to the DYNLIBDATA segment. */
	unsigned long long cand_sym[2], cand_str[2];
	cand_sym[0] = dynlib_off + symtab_val;
	cand_str[0] = dynlib_off + strtab_val;
	cand_sym[1] = symtab_val;
	cand_str[1] = strtab_val;
	for (int mode = 1; mode <= 2; mode++) {
		int idx = mode - 1;
		if (mcp_nid_candidate_ok(fd, m, cand_sym[idx], cand_str[idx])) {
			m->symtab_off = cand_sym[idx];
			m->strtab_off = cand_str[idx];
			m->mode = mode;
			return 0;
		}
	}
	return -7;
}

/* ---- Segmentos do modulo via dynlib_get_info_ex (espelho de lib/dl.c) --
 * Used ONLY as metadata for the in-segment check of the round-2b-prep
 * probe candidates: no module memory byte is read outside
 * the ranges reported here. The round-2a memory fallback was
 * REMOVED (CTO decision after QA F-01/F-02): DYNLIBDATA is not in the
 * user segments on this FW and derived candidates/scans are not
 * safe by construction. The FILE parser above stays (it fails
 * cleanly with parse_rc=-5 on the compressed SELF, touching no memory). */


/* st_value of the target NID (11 chars + '#'), or 0 if absent/read error.
 * Requires st_value != 0 (export). Bounds: name within strsz. */
static unsigned long long mcp_nid_lookup(int fd, struct mcp_nid_mod* m, const char* nid11) {
	for (unsigned long long i = 0; i < m->sym_count; i++) {
		unsigned char sym[24];
		if (mcp_read_at_elf(fd, m, m->symtab_off + i * 24, sym, 24) != 0) {
			return 0;
		}
		unsigned long long name_off = mcp_u32(sym);
		unsigned long long st_value = mcp_u64(sym + 8);
		if (!st_value || !name_off || name_off + 12 > m->strsz) {
			continue;
		}
		unsigned char nm[12];
		if (mcp_read_at_elf(fd, m, m->strtab_off + name_off, nm, 12) != 0) {
			return 0;
		}
		int eq = 1;
		for (int k = 0; k < 11; k++) {
			if (nm[k] != (unsigned char)nid11[k]) {
				eq = 0;
				break;
			}
		}
		if (eq && nm[11] == '#') {
			return st_value;
		}
	}
	return 0;
}
#endif /* PROBE_MODE */

static void delay_ms(unsigned long ms) {
	struct my_ts t0, t1;
	clock_gettime(0, &t0);
	unsigned long long start = (unsigned long long)t0.tv_sec * 1000UL + t0.tv_nsec / 1000000UL;
	while (1) {
		clock_gettime(0, &t1);
		unsigned long long now = (unsigned long long)t1.tv_sec * 1000UL + t1.tv_nsec / 1000000UL;
		if (now - start >= ms) {
			return;
		}
	}
}

static void notify(const char* msg) {
	void* libSceSysUtil = dlopen("/system/common/lib/libSceSysUtil.sprx", 0);
	int (*sceSysUtilSendSystemNotificationWithText)(int, const char*) =
		dlsym(libSceSysUtil, "sceSysUtilSendSystemNotificationWithText");
	if (sceSysUtilSendSystemNotificationWithText) {
		sceSysUtilSendSystemNotificationWithText(222, msg);
	}
}

static void concat_notify(const char* a, const char* b) {
	char msg[0x80];
	char* p = msg;
	while (*a && p < msg + sizeof(msg) - 1) *p++ = *a++;
	while (*b && p < msg + sizeof(msg) - 1) *p++ = *b++;
	*p = 0;
	notify(msg);
}

/* saves the launch appId (kill mode reads it back from this file) */
static void save_app_id(int app_id) {
	int fd = open("/data/mcp_appid.txt", 0x0001 | 0x0400 | 0x0200 /*W|TRUNC|CREAT*/, 0666);
	if (fd < 0) {
		return;
	}
	char buf[16];
	hex32(app_id, buf);
	write(fd, buf, mcp_strlen(buf));
	close(fd);
}

/* reads the last appId saved by launch (kill fallback) */
static int load_app_id(void) {
	int fd = open("/data/mcp_appid.txt", 0x0000 /*O_RDONLY*/);
	if (fd < 0) {
		return 0;
	}
	char buf[32];
	int n = read(fd, buf, (int)sizeof(buf) - 1);
	close(fd);
	if (n <= 0) {
		return 0;
	}
	buf[n] = 0;
	/* acha "0x" e converte hex */
	for (int i = 0; i + 1 < n; i++) {
		if (buf[i] == '0' && (buf[i + 1] == 'x' || buf[i + 1] == 'X')) {
			int v = 0;
			for (int j = i + 2; j < n; j++) {
				char c = buf[j];
				int d;
				if (c >= '0' && c <= '9') d = c - '0';
				else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
				else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
				else break;
				v = v * 16 + d;
			}
			return v;
		}
	}
	return 0;
}

/* Uninstalls via the official API and waits for the record to leave the database (max ~15s).
 * Tolerant of "app not installed": with AppExists==0 at the start (or right after an
 * uninstall that returned error), the final state is already reached and this function
 * returns 0 (no-op) WITHOUT blindly calling uninstall. It only errors if the app
 * still exists at the end: uninstall failed AND AppExists!=0, or uninstall
 * returned 0 but the wait timed out with AppExists still !=0. Returns
 * 0 only with exists_flag==0 confirmed. This holds for all
 * callers: PKG_REINSTALL (an error here only aborts if the app really is still
 * installed), the ALREADY_INSTALLED retry and uninstall-only mode
 * (uninstalling a missing app = no-op with a clear log). */
static int uninstall_and_wait(int (*uninstall)(const char*), int (*exists)(const char*, int*), const char* tid) {
	int exists_flag = 1;
	int erv = exists ? exists(tid, &exists_flag) : -1;
	log_hex("MCP: AppExists before uninstall rv=", erv);
	log_hex("MCP: AppExists before uninstall exists=", exists_flag);
	if (erv == 0 && exists_flag == 0) {
		log_line("MCP: uninstall skipped (app not installed)");
		return 0;
	}
	if (!uninstall) {
		log_line("MCP: uninstall unavailable (dlsym)");
		return -1;
	}
	int rv = uninstall(tid);
	log_hex("MCP: AppUnInstall rv=", rv);
	if (rv != 0) {
		/* The final state may already be reached (e.g. race with another
		 * uninstall): only an error if the app keeps existing. */
		exists_flag = 1;
		erv = exists ? exists(tid, &exists_flag) : -1;
		log_hex("MCP: AppExists after uninstall error rv=", erv);
		log_hex("MCP: AppExists after uninstall error exists=", exists_flag);
		if (erv == 0 && exists_flag == 0) {
			log_line("MCP: uninstall tolerated (app does not exist after error)");
			return 0;
		}
		return rv;
	}
	for (int i = 0; i < 100; i++) {
		exists_flag = 1;
		if (exists && exists(tid, &exists_flag) == 0 && exists_flag == 0) {
			break;
		}
		delay_ms(150);
	}
	log_hex("MCP: AppExists after wait=", exists_flag);
	if (exists_flag != 0) {
		/* Timeout: uninstall returned 0, but the app is still registered
		 * after the whole wait. Not success - report error to the
		 * caller so it does not notify an uninstall that did not happen. */
		log_line("MCP: uninstall timeout (app still exists after wait)");
		return -1;
	}
	return 0;
}

/* saves the install task id (progress mode reads it from this file) */
static void save_task_id(int task_id) {
	int fd = open("/data/mcp_taskid.txt", 0x0001 | 0x0400 | 0x0200 /*W|TRUNC|CREAT*/, 0666);
	if (fd < 0) {
		return;
	}
	char buf[16];
	hex32(task_id, buf);
	write(fd, buf, mcp_strlen(buf));
	close(fd);
}

/* ---- fluxo principal ----------------------------------------------------- */

int main(void) {
	log_line("MCP: main() entered");

	/* espaco livre do disco (FreeBSD statfs: v/u32, bsize/u32, blocks/bfree/bavail/u64) */
	{
		struct { unsigned int version; unsigned int bsize; unsigned long blocks; unsigned long bfree; unsigned long bavail; } sf;
		if (statfs("/data", &sf) == 0) {
			unsigned long long gb_total = (sf.blocks * (unsigned long long)sf.bsize) >> 30;
			unsigned long long gb_free = (sf.bavail * (unsigned long long)sf.bsize) >> 30;
			log_hex("MCP: /data total GB=", (int)gb_total);
			log_hex("MCP: /data FREE GB=", (int)gb_free);
		} else {
			log_line("MCP: statfs /data failed");
		}
	}

	struct jbc_cred cred;
	jbc_get_cred(&cred);
	jbc_jailbreak_cred(&cred);
	cred.jdir = 0;
	cred.sceProcType = 0x3800000000000010;
	cred.sonyCred = 0x40001c0000000000;
	cred.sceProcCap = 0x900000000000ff00;
	jbc_set_cred(&cred);

	void* usrsrv = dlopen("/system/common/lib/libSceUserService.sprx", 0);
	int (*sceUserServiceInitialize)(struct OrbisUserServiceInitializeParams*) =
		dlsym(usrsrv, "sceUserServiceInitialize");
	int (*sceUserServiceGetForegroundUser)(int*) =
		dlsym(usrsrv, "sceUserServiceGetForegroundUser");
	int (*sceUserServiceGetLoginUserIdList)(struct OrbisUserServiceLoginUserIdList*) =
		dlsym(usrsrv, "sceUserServiceGetLoginUserIdList");
	/* Headers variam (int/void); declaramos int(*)(int*) e baseamos a
	 * validity on the uid VALUE, not just the rv. */
	int (*sceUserServiceGetInitialUser)(int*) =
		dlsym(usrsrv, "sceUserServiceGetInitialUser");
	int (*sceUserServiceTerminate)(void) =
		dlsym(usrsrv, "sceUserServiceTerminate");

	void* appinst = dlopen("/system/common/lib/libSceAppInstUtil.sprx", 0);
	int (*sceAppInstUtilInitialize)(void) = dlsym(appinst, "sceAppInstUtilInitialize");
	int (*sceAppInstUtilAppUnInstall)(const char*) =
		dlsym(appinst, "sceAppInstUtilAppUnInstall");
	int (*sceAppInstUtilAppExists)(const char*, int*) =
		dlsym(appinst, "sceAppInstUtilAppExists");
	int (*sceAppInstUtilGetTitleIdFromPkg)(const char*, char*, int*) =
		dlsym(appinst, "sceAppInstUtilGetTitleIdFromPkg");

	log_hex("MCP: dlsym UserServiceInitialize=", sceUserServiceInitialize ? 1 : 0);
	log_hex("MCP: dlsym GetForegroundUser=", sceUserServiceGetForegroundUser ? 1 : 0);
	log_hex("MCP: dlsym GetLoginUserIdList=", sceUserServiceGetLoginUserIdList ? 1 : 0);
	log_hex("MCP: dlsym GetInitialUser=", sceUserServiceGetInitialUser ? 1 : 0);
	log_hex("MCP: dlsym UserServiceTerminate=", sceUserServiceTerminate ? 1 : 0);
	log_hex("MCP: dlsym AppInstUtilInitialize=", sceAppInstUtilInitialize ? 1 : 0);
	log_hex("MCP: dlsym AppUnInstall=", sceAppInstUtilAppUnInstall ? 1 : 0);
	log_hex("MCP: dlsym AppExists=", sceAppInstUtilAppExists ? 1 : 0);
	log_hex("MCP: dlsym GetTitleIdFromPkg=", sceAppInstUtilGetTitleIdFromPkg ? 1 : 0);

	/* ---- User resolution (chain with provenance) -------------------
	 * foreground -> login_list -> initial -> fallback 0x10000000 (nunca
	 * silencioso). Terminate SO se Initialize retornou 0; se Initialize
	 * fail (or the symbol is missing), we STILL try the getters. The
	 * getters run with the service initialized when possible; Terminate
	 * fecha o ciclo uma vez so, no fim da cadeia. */
	struct OrbisUserServiceInitializeParams init_params = {
		.priority = ORBIS_KERNEL_PRIO_FIFO_NORMAL,
	};
	int init_rv = -1;
	if (sceUserServiceInitialize) {
		init_rv = sceUserServiceInitialize(&init_params);
	}
	log_hex("MCP: UserServiceInitialize rv=", init_rv);

	int fg_uid = 0;
	int fg_rv = -1;
	if (sceUserServiceGetForegroundUser) {
		fg_rv = sceUserServiceGetForegroundUser(&fg_uid);
	}
	log_hex("MCP: fgUser rv=", fg_rv);
	log_hex("MCP: fgUser uid=", fg_uid);
	log_hex("MCP: GetForegroundUser rv=", fg_rv);
	log_hex("MCP: uid=", fg_uid);

	struct OrbisUserServiceLoginUserIdList login_list;
	int login_rv = -1;
	int login_uid = ORBIS_USER_SERVICE_USER_ID_INVALID;
	for (int i = 0; i < 4; i++) {
		login_list.user_id[i] = ORBIS_USER_SERVICE_USER_ID_INVALID;
	}
	if (sceUserServiceGetLoginUserIdList) {
		login_rv = sceUserServiceGetLoginUserIdList(&login_list);
		/* Slots are only accepted with rv==0 (the struct is pre-filled
		 * with -1, so a failing call that writes nothing is rejected). */
		if (login_rv == 0) {
			for (int i = 0; i < 4; i++) {
				if (login_list.user_id[i] > 0 && login_uid == ORBIS_USER_SERVICE_USER_ID_INVALID) {
					login_uid = login_list.user_id[i];
				}
			}
		}
	}
	log_hex("MCP: loginList rv=", login_rv);
	log_hex("MCP: loginList uid=", login_uid);
	log_hex("MCP: loginList[0]=", login_list.user_id[0]);
	log_hex("MCP: loginList[1]=", login_list.user_id[1]);
	log_hex("MCP: loginList[2]=", login_list.user_id[2]);
	log_hex("MCP: loginList[3]=", login_list.user_id[3]);

	int initial_uid = 0;
	int initial_rv = -1;
	if (sceUserServiceGetInitialUser) {
		initial_rv = sceUserServiceGetInitialUser(&initial_uid);
	}
	log_hex("MCP: initialUser rv=", initial_rv);
	log_hex("MCP: initialUser uid=", initial_uid);

	if (init_rv == 0 && sceUserServiceTerminate) {
		int term_rv = sceUserServiceTerminate();
		log_hex("MCP: UserServiceTerminate rv=", term_rv);
	} else {
		log_line("MCP: UserServiceTerminate skipped (Initialize failed or unavailable)");
	}

	int uid = 0x10000000;
	const char* user_source = "fallback";
	/* foreground and login_list require rv==0; initial is accepted by uid VALUE
	 * (headers vary int/void, so we do not require its rv). */
	if (fg_rv == 0 && fg_uid > 0 && fg_uid != ORBIS_USER_SERVICE_USER_ID_INVALID) {
		uid = fg_uid;
		user_source = "foreground";
	} else if (login_rv == 0 && login_uid > 0 && login_uid != ORBIS_USER_SERVICE_USER_ID_INVALID) {
		uid = login_uid;
		user_source = "login_list";
	} else if (initial_uid > 0 && initial_uid != ORBIS_USER_SERVICE_USER_ID_INVALID) {
		uid = initial_uid;
		user_source = "initial";
	}
	/* Without a valid userId the launch does not bind the app to any profile and
	 * pad input stays dead in the game; the 0x10000000 fallback (primary/
	 * system user) is the last resort, always logged with its source. */
	log_hex("MCP: resolved uid=", uid);
	if (user_source[0] == 'f' && user_source[1] == 'a') {
		log_hex("MCP: primary fallback uid=", uid);
	}
	log_user_resolution(uid, user_source);

	/* AppInstUtil is only needed to install/uninstall. In launch/kill/progress
	 * modes it is unused and initializing the install subsystem inside
	 * ShellCore holds resources (direct memory/threads)
	 * right during app startup - already observed to hinder
	 * app boot (fewer cores/no free direct memory). */
#if !LAUNCH_MODE && !KILL_MODE && !PROGRESS_MODE && !PROBE_MODE
	if (sceAppInstUtilInitialize()) {
		log_line("MCP: AppInstUtilInitialize failed");
		notify("MCP: AppInstUtil error");
		return -1;
	}
#else
	log_line("MCP: AppInstUtil init skipped (launch/kill/progress/probe mode)");
#endif

#if PROBE_MODE
	/* ---- PROBE MODE: only checks symbols/libs (launches nothing) ------------ */
	{
		void* sysCommon = dlopen("/system/common/lib/libSceSystemService.sprx", 0);
		void* sysPriv = dlopen("/system/priv/lib/libSceSystemService.sprx", 0);
		void* lncCommon = dlopen("/system/common/lib/libSceLncUtil.sprx", 0);
		void* lncPriv = dlopen("/system/priv/lib/libSceLncUtil.sprx", 0);
		log_hex("MCP: probe dlopen common/SystemService=", sysCommon ? 1 : 0);
		log_hex("MCP: probe dlopen priv/SystemService=", sysPriv ? 1 : 0);
		log_hex("MCP: probe dlopen common/LncUtil=", lncCommon ? 1 : 0);
		log_hex("MCP: probe dlopen priv/LncUtil=", lncPriv ? 1 : 0);
		log_hex("MCP: probe common/SystemServiceLaunchApp=",
			dlsym(sysCommon, "sceSystemServiceLaunchApp") ? 1 : 0);
		log_hex("MCP: probe common/LncUtilLaunchApp=",
			dlsym(sysCommon, "sceLncUtilLaunchApp") ? 1 : 0);
		log_hex("MCP: probe priv/SystemServiceLaunchApp=",
			dlsym(sysPriv, "sceSystemServiceLaunchApp") ? 1 : 0);
		log_hex("MCP: probe priv/LncUtilLaunchApp=",
			dlsym(sysPriv, "sceLncUtilLaunchApp") ? 1 : 0);
		log_hex("MCP: probe common/LncUtil=",
			dlsym(lncCommon, "sceLncUtilLaunchApp") ? 1 : 0);
		log_hex("MCP: probe priv/LncUtil=",
			dlsym(lncPriv, "sceLncUtilLaunchApp") ? 1 : 0);
		log_hex("MCP: probe priv/GetAppIdOfRunningBigApp=",
			dlsym(sysPriv, "sceSystemServiceGetAppIdOfRunningBigApp") ? 1 : 0);
		log_hex("MCP: probe common/GetAppIdOfRunningBigApp=",
			dlsym(sysCommon, "sceSystemServiceGetAppIdOfRunningBigApp") ? 1 : 0);
		log_hex("MCP: probe common/GetAppIdOfBigApp=",
			dlsym(sysCommon, "sceSystemServiceGetAppIdOfBigApp") ? 1 : 0);
		log_hex("MCP: probe priv/GetAppIdOfBigApp=",
			dlsym(sysPriv, "sceSystemServiceGetAppIdOfBigApp") ? 1 : 0);
		log_hex("MCP: probe priv/KillApp=",
			dlsym(sysPriv, "sceSystemServiceKillApp") ? 1 : 0);
		log_hex("MCP: probe common/KillApp=",
			dlsym(sysCommon, "sceSystemServiceKillApp") ? 1 : 0);
		log_hex("MCP: probe priv/LncUtilKillApp=",
			dlsym(sysPriv, "sceLncUtilKillApp") ? 1 : 0);
		log_hex("MCP: probe common/LncUtilKillApp=",
			dlsym(sysCommon, "sceLncUtilKillApp") ? 1 : 0);
		/* Round 1 (diagnostics for round 2): LncUtil symbols that the
		 * launch tries by name on the common handle + FW version.
		 * sceKernelGetProsperoSystemSwVersion: presence only — no
		 * reliable prototype for PS4 in the repo headers, do NOT call.
		 * sceKernelGetSystemSwVersion: layout confirmado (shadPS4
		 * SwVersionStruct: u64 struct_size, text[0x1c], u32 hex = 0x28;
		 * Orbis-Toolbox sets Size=sizeof before the call). */
		log_hex("MCP: probe common/LncUtilInitialize=",
			dlsym(sysCommon, "sceLncUtilInitialize") ? 1 : 0);
		log_hex("MCP: probe common/LncUtilSetAppFocus=",
			dlsym(sysCommon, "sceLncUtilSetAppFocus") ? 1 : 0);
		log_hex("MCP: probe common/LncUtilStartLaunchAppByTitleId=",
			dlsym(sysCommon, "sceLncUtilStartLaunchAppByTitleId") ? 1 : 0);
		log_hex("MCP: probe common/LncUtilGetAppIdOfRunningBigApp=",
			dlsym(sysCommon, "sceLncUtilGetAppIdOfRunningBigApp") ? 1 : 0);
		{
			void* kern = dlopen("/system/common/lib/libSceKernel.sprx", 0);
			log_hex("MCP: probe dlopen Kernel=", kern ? 1 : 0);
			if (!kern) {
				kern = dlopen("libSceKernel.sprx", 0);
				log_hex("MCP: probe dlopen KernelSoname=", kern ? 1 : 0);
			}
			log_hex("MCP: probe KernelGetProsperoSystemSwVersion=",
				dlsym(kern, "sceKernelGetProsperoSystemSwVersion") ? 1 : 0);
			int (*get_sw_version)(void*) = dlsym(kern, "sceKernelGetSystemSwVersion");
			log_hex("MCP: probe KernelGetSystemSwVersion=", get_sw_version ? 1 : 0);
			if (get_sw_version) {
				unsigned long long swver[8];
				memset(swver, 0, sizeof(swver));
				swver[0] = (unsigned long long)sizeof(swver);
				int srv = get_sw_version(swver);
				log_hex("MCP: probe FW rv=", srv);
				log_hex("MCP: probe FW hex=", (int)((unsigned int*)swver)[9]);
				{
					char fwmsg[0x40];
					char* fp = fwmsg;
					const char* fpre = "MCP: probe FW texto=";
					while (*fpre && fp < fwmsg + sizeof(fwmsg) - 1) *fp++ = *fpre++;
					const char* ftxt = (const char*)swver + 8;
					while (*ftxt && fp < fwmsg + sizeof(fwmsg) - 1) *fp++ = *ftxt++;
					*fp = 0;
					log_line(fwmsg);
				}
			}
		}
		/* Round 2a: NID resolver by parsing the file (see helpers
		 * acima). Probe-only: resolve e loga endereco/offset de cada
		 * target WITHOUT calling any new LncUtil function. Base derived
		 * do simbolo-controle sceSystemServiceLaunchApp (dlsym por nome
		 * vs NID l4FB3wNa-Ac) — match/mismatch logged as verdict. */
		{
			int nfd = open("/system/common/lib/libSceSystemService.sprx", 0);
			log_hex("MCP: probe NID open=", nfd >= 0 ? 1 : 0);
			if (nfd >= 0) {
				struct mcp_nid_mod nmod;
				int prc = mcp_nid_parse(nfd, &nmod);
				log_hex("MCP: probe NID parse_rc=", prc);
				for (int si = 0; si < nmod.seg_count; si++) {
					log_hex("MCP: probe NID seg_idblk=",
						(int)((nmod.seg_id[si] << 1) | (unsigned int)nmod.seg_blocked[si]));
					log_hex64("MCP: probe NID seg_foff=", nmod.seg_foff[si]);
					log_hex64("MCP: probe NID seg_fsz=", nmod.seg_fsz[si]);
				}
				for (int pi2 = 0; pi2 < nmod.phdr_count; pi2++) {
					log_hex("MCP: probe NID phdr_type=", (int)nmod.phdr_type[pi2]);
					log_hex64("MCP: probe NID phdr_off=", nmod.phdr_off[pi2]);
					log_hex64("MCP: probe NID phdr_vaddr=", nmod.phdr_vaddr[pi2]);
					log_hex64("MCP: probe NID phdr_fsz=", nmod.phdr_filesz[pi2]);
				}
				if (prc == 0) {
					log_hex("MCP: probe NID mode=", nmod.mode);
					log_hex("MCP: probe NID sym_count=", (int)nmod.sym_count);
					void* ctrl_named = dlsym(sysCommon, "sceSystemServiceLaunchApp");
					unsigned long long ctrl_val =
						mcp_nid_lookup(nfd, &nmod, "l4FB3wNa-Ac");
					unsigned long long nbase = (ctrl_named && ctrl_val)
						? (unsigned long long)ctrl_named - ctrl_val : 0;
					log_hex64("MCP: probe NID ctrl_named_addr=",
						(unsigned long long)ctrl_named);
					log_hex("MCP: probe NID ctrl_offset=", (int)ctrl_val);
					log_hex64("MCP: probe NID ctrl_nid_addr=",
						(ctrl_val && nbase) ? nbase + ctrl_val : 0);
					log_line((ctrl_named && nbase &&
							nbase + ctrl_val == (unsigned long long)ctrl_named)
						? "MCP: probe NID ctrl match"
						: "MCP: probe NID ctrl MISMATCH");
#define MCP_NID_PROBE(label, nidstr) do { \
					unsigned long long v_ = mcp_nid_lookup(nfd, &nmod, nidstr); \
					log_hex("MCP: probe NID " label " present=", v_ ? 1 : 0); \
					log_hex("MCP: probe NID " label " offset=", (int)v_); \
					log_hex64("MCP: probe NID " label " addr=", \
						(v_ && nbase) ? nbase + v_ : 0); \
				} while (0)
					MCP_NID_PROBE("LncUtilInitialize", "f-Q8Nd33FBc");
					MCP_NID_PROBE("LncUtilLaunchApp", "+nRJUD-7qCk");
					MCP_NID_PROBE("LncUtilSetAppFocus", "v7DYuX0G5TQ");
					MCP_NID_PROBE("LncUtilStartLaunchAppByTitleId", "r07vD4SP2sc");
					MCP_NID_PROBE("LncUtilGetAppIdOfRunningBigApp", "SoQULIDd9V4");
					MCP_NID_PROBE("LncUtilGetAppFocusedAppId", "rPDLpn5xox8");
					MCP_NID_PROBE("LncUtilSetControllerFocus", "X8gYbyLG1wk");
					MCP_NID_PROBE("LncUtilSetControllerFocusPermission", "NJYAQeP3z7c");
					MCP_NID_PROBE("LncUtilKillApp", "SZ2uH5Abws8");
					MCP_NID_PROBE("bogus", "AAAAAAAAAAA");
#undef MCP_NID_PROBE
				}
				close(nfd);
			}
		}
		/* Round 2b-prep: candidates by control-relative offset
		 * (calling NOTHING). Control = address of the by-name dlsym of
		 * sceSystemServiceLaunchApp. In-segment conferido via
		 * dynlib_get_info_ex (kernel-reported ranges); the first 16 bytes
		 * are only read if the candidate lies entirely
		 * dentro de um segmento reportado. */
		{
			struct mcp_module_info_ex cmi;
			memset(&cmi, 0, sizeof(cmi));
			cmi.st_size = sizeof(cmi);
			int cmi_ok = dynlib_get_info_ex((int)(long long)sysCommon, 0, &cmi) == 0;
			log_hex("MCP: probe cand getinfo=", cmi_ok ? 1 : 0);
			void* ctrl_fn = dlsym(sysCommon, "sceSystemServiceLaunchApp");
			log_hex64("MCP: probe cand ctrl_addr=", (unsigned long long)ctrl_fn);
			if (!ctrl_fn) {
				log_line("MCP: probe cand no control (dlsym failed)");
			} else {
#define MCP_CAND_PROBE(label, offexpr) do { \
					long long off_ = (long long)(offexpr); \
					log_hex("MCP: probe cand " label " off=", (int)off_); \
					if (off_ >= 0) { \
						unsigned long long cand_ = (unsigned long long)ctrl_fn + (unsigned long long)off_; \
						log_hex64("MCP: probe cand " label " addr=", cand_); \
						int in_seg_ = 0; \
						if (cmi_ok) { \
							for (int si_ = 0; si_ < (int)cmi.segment_count && si_ < 4; si_++) { \
								unsigned long long lo_ = cmi.segments[si_].addr; \
								unsigned long long hi_ = lo_ + cmi.segments[si_].size; \
								if (cand_ >= lo_ && cand_ + 16 <= hi_) in_seg_ = 1; \
							} \
						} \
						log_hex("MCP: probe cand " label " in_segment=", in_seg_); \
						if (in_seg_) { \
							char msg_[0x80]; \
							char* p_ = msg_; \
							const char* pre_ = "MCP: probe cand " label " bytes16="; \
							while (*pre_ && p_ < msg_ + sizeof(msg_) - 34) *p_++ = *pre_++; \
							const char* hexd_ = "0123456789ABCDEF"; \
							for (int bi_ = 0; bi_ < 16; bi_++) { \
								unsigned char bv_ = *(volatile unsigned char*)(cand_ + bi_); \
								*p_++ = hexd_[(bv_ >> 4) & 0xF]; \
								*p_++ = hexd_[bv_ & 0xF]; \
							} \
							*p_ = 0; \
							log_line(msg_); \
						} \
					} \
				} while (0)
				MCP_CAND_PROBE("LncUtilInitialize", MCP_LNC_INIT_OFF);
				MCP_CAND_PROBE("LncUtilLaunchApp", MCP_LNC_LAUNCH_OFF);
				MCP_CAND_PROBE("LncUtilSetAppFocus", MCP_LNC_FOCUS_OFF);
				MCP_CAND_PROBE("LncUtilStartLaunchAppByTitleId", MCP_LNC_START_OFF);
				MCP_CAND_PROBE("LncUtilSetControllerFocus", MCP_LNC_SETCTRL_OFF);
				MCP_CAND_PROBE("LncUtilSetControllerFocusPermission", MCP_LNC_SETPERM_OFF);
				MCP_CAND_PROBE("LncUtilKillApp", MCP_LNC_KILLAPP_OFF);
#undef MCP_CAND_PROBE
			}
		}
		log_hex("MCP: probe saved appid=", load_app_id());
		log_hex("MCP: probe sizeof(LncAppParam)=", (int)sizeof(struct lnc_app_param));
		log_hex("MCP: probe offsetof user_id=", (int)__builtin_offsetof(struct lnc_app_param, user_id));
		/* Same launch user-resolution chain (launches nothing):
		 * UserService symbols + fg/login list/initial/final source. */
		log_hex("MCP: probe dlsym UserServiceInitialize=", sceUserServiceInitialize ? 1 : 0);
		log_hex("MCP: probe dlsym GetForegroundUser=", sceUserServiceGetForegroundUser ? 1 : 0);
		log_hex("MCP: probe dlsym GetLoginUserIdList=", sceUserServiceGetLoginUserIdList ? 1 : 0);
		log_hex("MCP: probe dlsym GetInitialUser=", sceUserServiceGetInitialUser ? 1 : 0);
		log_hex("MCP: probe dlsym UserServiceTerminate=", sceUserServiceTerminate ? 1 : 0);
		log_hex("MCP: probe fgUser rv=", fg_rv);
		log_hex("MCP: probe fgUser uid=", fg_uid);
		log_hex("MCP: probe loginList rv=", login_rv);
		log_hex("MCP: probe loginList[0]=", login_list.user_id[0]);
		log_hex("MCP: probe loginList[1]=", login_list.user_id[1]);
		log_hex("MCP: probe loginList[2]=", login_list.user_id[2]);
		log_hex("MCP: probe loginList[3]=", login_list.user_id[3]);
		log_hex("MCP: probe initialUser rv=", initial_rv);
		log_hex("MCP: probe initialUser uid=", initial_uid);
		log_hex("MCP: probe resolved uid=", uid);
		log_user_resolution(uid, user_source);
		notify("MCP: launch probe finished");
		return 0;
	}
#endif

#if LAUNCH_MODE
	/* ---- LAUNCH MODE: launches the app ------------------------------------------ */
	{
		void* sysSvc = dlopen("/system/common/lib/libSceSystemService.sprx", 0);
		void* sysPriv = dlopen("/system/priv/lib/libSceSystemService.sprx", 0);
		void* lncSvc = dlopen("/system/common/lib/libSceLncUtil.sprx", 0);
		void* lncPriv = dlopen("/system/priv/lib/libSceLncUtil.sprx", 0);
		unsigned int (*sceSystemServiceLaunchApp)(const char*, const char**, void*) =
			dlsym(sysSvc, "sceSystemServiceLaunchApp");
		unsigned int (*sceLncUtilLaunchApp)(const char*, const char**, void*) =
			dlsym(sysSvc, "sceLncUtilLaunchApp");
		if (!sceSystemServiceLaunchApp && sysPriv) {
			sceSystemServiceLaunchApp = dlsym(sysPriv, "sceSystemServiceLaunchApp");
		}
		if (!sceLncUtilLaunchApp && lncSvc) {
			sceLncUtilLaunchApp = dlsym(lncSvc, "sceLncUtilLaunchApp");
		}
		if (!sceLncUtilLaunchApp && lncPriv) {
			sceLncUtilLaunchApp = dlsym(lncPriv, "sceLncUtilLaunchApp");
		}
		/* Round 1 (dead pad): LncUtil by NAME on the common handle
		 * of libSceSystemService (the one that loads). Confirmed signatures:
		 * OOSDK LibLncUtil chama sceLncUtilSetAppFocus(appId, 0) -> int;
		 * sceLncUtilInitialize(void) -> int (shadPS4/OpenOrbis).
		 * Round 2c: offsets relative to the control symbol (derived on
		 * the server via FTP from the console ELF; sentinel -1 without env)
		 * are used by the LAUNCH block below with full fallback to
		 * these by-name paths. */
		int (*sceLncUtilInitialize)(void) = dlsym(sysSvc, "sceLncUtilInitialize");
		int (*sceLncUtilSetAppFocus)(int, int) = dlsym(sysSvc, "sceLncUtilSetAppFocus");
		void* sceLncUtilStartLaunchAppByTitleId_fn =
			dlsym(sysSvc, "sceLncUtilStartLaunchAppByTitleId");
		log_hex("MCP: dlsym SystemServiceLaunchApp=", sceSystemServiceLaunchApp ? 1 : 0);
		log_hex("MCP: dlsym LncUtilLaunchApp=", sceLncUtilLaunchApp ? 1 : 0);
		log_hex("MCP: dlsym LncUtilInitialize=", sceLncUtilInitialize ? 1 : 0);
		log_hex("MCP: dlsym LncUtilSetAppFocus=", sceLncUtilSetAppFocus ? 1 : 0);
		log_hex("MCP: dlsym LncUtilStartLaunchAppByTitleId=",
			sceLncUtilStartLaunchAppByTitleId_fn ? 1 : 0);
		if (!sceLncUtilLaunchApp && !sceSystemServiceLaunchApp) {
			log_line("MCP: dlsym launch failed");
			notify("MCP: LncUtil unavailable");
			return -1;
		}

		unsigned int app_id;
		/* Round 2c: LncUtil path by OFFSET derived on the server
		 * (server._lncutil_rel_offsets via FTP from the console ELF;
		 * sentinel -1 without env = unavailable), with full fallback
		 * to the by-name/SystemService path below. Order:
		 * Initialize (offset, else name) -> LaunchApp (offset,
		 * else name/SystemService) -> SetAppFocus (offset, else
		 * name). Never initialize twice. AppInstUtil is NOT
		 * initialized in launch (see the comment at the start of main). */
		struct mcp_module_info_ex lmi;
		memset(&lmi, 0, sizeof(lmi));
		lmi.st_size = sizeof(lmi);
		int lmi_ok = dynlib_get_info_ex((int)(long long)sysSvc, 0, &lmi) == 0;
		unsigned long long ctrl_addr = (unsigned long long)sceSystemServiceLaunchApp;
		int init_done = 0;
		int in_seg_i = 0;
		unsigned long long cand_init = mcp_lnc_cand(&lmi, lmi_ok, ctrl_addr, MCP_LNC_INIT_OFF, &in_seg_i);
		if (cand_init && in_seg_i && mcp_lnc_plausible(cand_init)) {
			log_hex("MCP: LncUtilInitialize(off) rv=", ((int (*)(void))cand_init)());
			init_done = 1;
		} else if (sceLncUtilInitialize) {
			log_hex("MCP: LncUtilInitialize rv=", sceLncUtilInitialize());
			init_done = 1;
		}
		log_user_resolution(uid, user_source);
		/* struct LncAppParam: u32 sz em 0x00, user_id em 0x04, check_flag em 0x14.
		 * Confirmado no SDK (orbis/_types/sys_service.h). check_flag=0
		 * (Flag_None, etaHEN default): with 2 (SkipSystemUpdateCheck) the app
		 * may come up in BACKGROUND without focus — the pad stays dead (input
		 * goes to the ShellUI). See also the best-effort SetAppFocus after
		 * um launch bem-sucedido, abaixo. */
		struct lnc_app_param p;
		memset(&p, 0, sizeof(p));
		p.sz = sizeof(p);
		p.user_id = uid;
		p.check_flag = 0;
		log_hex("MCP: param sz=", (int)p.sz);
		log_hex("MCP: param user_id=", (int)p.user_id);
		log_hex("MCP: param check_flag=", (int)p.check_flag);
		/* Attempt via the LncUtil offset path (2c). */
		int in_seg_l = 0;
		unsigned long long cand_launch = mcp_lnc_cand(&lmi, lmi_ok, ctrl_addr, MCP_LNC_LAUNCH_OFF, &in_seg_l);
		if (cand_launch && in_seg_l && mcp_lnc_plausible(cand_launch)) {
			log_line("MCP: using sceLncUtilLaunchApp (offset)");
			app_id = ((unsigned int (*)(const char*, const char**, void*))cand_launch)(PKG_LAUNCH_TID, 0, &p);
			log_hex("MCP: LaunchApp(off) rv=", (int)app_id);
			if ((int)app_id > 0) {
				save_app_id((int)app_id);
				log_hex("MCP: app launched, appId=", (int)app_id);
				int in_seg_f = 0;
				unsigned long long cand_focus = mcp_lnc_cand(&lmi, lmi_ok, ctrl_addr, MCP_LNC_FOCUS_OFF, &in_seg_f);
				if (cand_focus && in_seg_f && mcp_lnc_plausible(cand_focus)) {
					log_hex("MCP: LncUtilSetAppFocus(off) rv=", ((int (*)(int, int))cand_focus)((int)app_id, 0));
				} else if (sceLncUtilSetAppFocus) {
					log_hex("MCP: LncUtilSetAppFocus rv=", sceLncUtilSetAppFocus((int)app_id, 0));
				}
				notify("MCP: app launched!");
				return 0;
			}
			log_line("MCP: offset launch failed; SystemService fallback");
		}
		/* Fallback: by-name/SystemService path (current behavior).
		 * Does not re-initialize if Initialize already ran above. */
		if (!init_done && sceLncUtilInitialize) {
			log_hex("MCP: LncUtilInitialize rv=", sceLncUtilInitialize());
			init_done = 1;
		}
		unsigned int (*launch_fn)(const char*, const char**, void*);
		if (sceLncUtilLaunchApp) {
			launch_fn = sceLncUtilLaunchApp;
			log_line("MCP: using sceLncUtilLaunchApp");
		} else {
			launch_fn = sceSystemServiceLaunchApp;
			log_line("MCP: using sceSystemServiceLaunchApp");
		}
		app_id = launch_fn(PKG_LAUNCH_TID, 0, &p);
		log_hex("MCP: LaunchApp rv=", (int)app_id);
		if ((int)app_id < 0) {
			char code[12];
			hex32((int)app_id, code);
			concat_notify("MCP: launch failed ", code);
			return -1;
		}
		save_app_id((int)app_id);
		log_hex("MCP: app launched, appId=", (int)app_id);
		/* Best-effort: bring the freshly launched app to focus (pad). */
		if (sceLncUtilSetAppFocus) {
			log_hex("MCP: LncUtilSetAppFocus rv=", sceLncUtilSetAppFocus((int)app_id, 0));
		}
		notify("MCP: app launched!");
		return 0;
	}
#endif

#if KILL_MODE
	/* ---- KILL MODE: terminates the running big app ---- */
	{
		void* sysSvc = dlopen("/system/common/lib/libSceSystemService.sprx", 0);
		void* sysPriv = dlopen("/system/priv/lib/libSceSystemService.sprx", 0);
		int (*get_big_app)(void) = dlsym(sysSvc, "sceSystemServiceGetAppIdOfBigApp");
		int (*kill_app)(int, int, void*, void*) = dlsym(sysSvc, "sceSystemServiceKillApp");
		if (!get_big_app) {
			get_big_app = dlsym(sysSvc, "sceSystemServiceGetAppIdOfRunningBigApp");
		}
		if (!get_big_app && sysPriv) {
			get_big_app = dlsym(sysPriv, "sceSystemServiceGetAppIdOfBigApp");
		}
		if (!get_big_app && sysPriv) {
			get_big_app = dlsym(sysPriv, "sceSystemServiceGetAppIdOfRunningBigApp");
		}
		if (!kill_app && sysPriv) {
			kill_app = dlsym(sysPriv, "sceSystemServiceKillApp");
		}
		log_hex("MCP: dlsym GetRunningBigApp=", get_big_app ? 1 : 0);
		log_hex("MCP: dlsym KillApp=", kill_app ? 1 : 0);
		int app_id = 0;
		if (get_big_app) {
			app_id = get_big_app();
			log_hex("MCP: running big app id=", app_id);
		}
		/* Do NOT use the saved-file fallback (load_app_id): if get_big_app()
		 * returned no app, the saved value may be from an old app or even
		 * the ShellUI/menu itself — killing that id turns off the whole console.
		 * Kill is only safe with the real running big app id. */
		if (app_id <= 0) {
			log_line("MCP: no big app running; kill aborted (safe)");
			notify("MCP: no app to terminate");
			return 0;
		}
		/* Extra safety: only kills game app IDs (0x6xxxxxxx). System/UI IDs
		 * (e.g. ShellUI) must never be passed to KillApp —
		 * killing one of them turns off the whole console. */
		if ((app_id & 0xFF000000) != 0x60000000) {
			log_line("MCP: app id is not a game (0x6...); kill aborted (safe)");
			log_hex("MCP: rejected app id=", app_id);
			notify("MCP: kill aborted (invalid id)");
			return 0;
		}
		if (kill_app) {
			int rv = kill_app(app_id, -1, 0, 0);
			log_hex("MCP: KillApp rv=", rv);
			if (rv == 0) {
				notify("MCP: app terminated");
				return 0;
			}
		}
		log_line("MCP: kill unavailable in this state");
		notify("MCP: kill unavailable");
		return -1;
	}
#endif

#if INSTALL_MODE
	/* ---- INSTALL MODE: pkg already uploaded via FTP (local path on the console) -- */
	{
		void* bgft = dlopen("/system/common/lib/libSceBgft.sprx", 0);
		int (*sceBgftInitialize)(struct bgft_init_params*) =
			dlsym(bgft, "sceBgftServiceIntInit");
		int (*sceBgftRegisterByStorageEx)(struct bgft_download_param_ex*, int*) =
			dlsym(bgft, "sceBgftServiceIntDownloadRegisterTaskByStorageEx");
		int (*sceBgftStartTask)(int) =
			dlsym(bgft, "sceBgftServiceIntDownloadStartTask");
		log_hex("MCP: dlsym ByStorageEx=", sceBgftRegisterByStorageEx ? 1 : 0);
		if (!sceBgftInitialize || !sceBgftRegisterByStorageEx || !sceBgftStartTask) {
			log_line("MCP: dlsym BGFT failed");
			notify("MCP: BGFT ByStorage unavailable");
			return -1;
		}

		struct bgft_init_params ip = {
			.mem = mmap(NULL, 0x100000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0),
			.size = 0x100000,
		};
		int rv = sceBgftInitialize(&ip);
		log_hex("MCP: BGFT init rv=", rv);

		char tid[16];
		int is_app = 0;
		if (sceAppInstUtilGetTitleIdFromPkg(PKG_INSTALL_PATH, tid, &is_app)) {
			/* best-effort: o TID vindo do header do pkg (PKG_TID) resolve */
			log_line("MCP: GetTitleIdFromPkg failed (using TID from header via MCP)");
			if (PKG_TID[0]) {
				int i = 0;
				while (PKG_TID[i] && i < 15) {
					tid[i] = PKG_TID[i];
					i++;
				}
				tid[i] = 0;
			} else {
				log_line("MCP: invalid pkg (no TID)");
				notify("MCP: invalid pkg");
				return -1;
			}
		}
		tid[15] = 0;
		log_line("MCP: TID do pkg:");
		log_line(tid);

#ifdef PKG_REINSTALL
		/* Tolerant reinstall (console layer): only uninstalls if the app
		 * exists. Missing app -> clean install straight into BGFT. If
		 * AppExists fails, installs directly without uninstalling (the
		 * ALREADY_INSTALLED retry below covers the race). */
		{
			int reinstall_exists = 1;
			int reinstall_erv = sceAppInstUtilAppExists ? sceAppInstUtilAppExists(tid, &reinstall_exists) : -1;
			log_hex("MCP: reinstall AppExists rv=", reinstall_erv);
			log_hex("MCP: reinstall AppExists=", reinstall_exists);
			if (reinstall_erv == 0 && reinstall_exists == 0) {
				log_line("MCP: reinstall skipped (app not installed)");
			} else if (reinstall_erv != 0) {
				log_line("MCP: reinstall AppExists error; installing directly without uninstalling");
			} else if (uninstall_and_wait(sceAppInstUtilAppUnInstall, sceAppInstUtilAppExists, tid)) {
				notify("MCP: failed to uninstall old version");
				return -1;
			}
		}
#endif

		struct bgft_download_param_ex pex;
		memset(&pex, 0, sizeof(pex));
		pex.param.entitlement_type = 5;
		pex.param.id = "";
		pex.param.content_url = PKG_INSTALL_PATH;
		pex.param.content_name = "MCP";
		pex.param.icon_path = "/update/fakepic.png";
		pex.param.playgo_scenario_id = "0";
		pex.param.option = BGFT_TASK_OPTION_DISABLE_CDN_QUERY_PARAM;
		pex.slot = 0;

		int task = BGFT_INVALID_TASK_ID;
		rv = sceBgftRegisterByStorageEx(&pex, &task);
		log_hex("MCP: register rv=", rv);

		if (rv == BGFT_ERROR_ALREADY_INSTALLED || rv == 0x80990015) {
			log_line("MCP: already installed; uninstalling and trying again");
			if (uninstall_and_wait(sceAppInstUtilAppUnInstall, sceAppInstUtilAppExists, tid)) {
				notify("MCP: failed to uninstall old version");
				return -1;
			}
			rv = sceBgftRegisterByStorageEx(&pex, &task);
			log_hex("MCP: register retry rv=", rv);
		}

		if (rv) {
			log_hex("MCP: register failed: ", rv);
			concat_notify("MCP: BGFT error ", "");
			return -1;
		}

		rv = sceBgftStartTask(task);
		log_hex("MCP: start task rv=", rv);
		log_hex("MCP: task id=", task);
		save_task_id(task);
		if (rv == 0) {
			notify("MCP: installation sent!");
			return 0;
		}
		notify("MCP: failed to start task");
		return -1;
	}
#endif

#if PROGRESS_MODE
	/* ---- PROGRESS MODE: queries the install task state ---- */
	{
		void* bgft = dlopen("/system/common/lib/libSceBgft.sprx", 0);
		int (*sceBgftDownloadGetProgress)(int, void*) =
			dlsym(bgft, "sceBgftServiceDownloadGetProgress");
		log_hex("MCP: dlsym GetProgress=", sceBgftDownloadGetProgress ? 1 : 0);
		if (!sceBgftDownloadGetProgress) {
			log_line("MCP: dlsym GetProgress failed");
			notify("MCP: GetProgress unavailable");
			return -1;
		}

		int task_id = 0;
		{
			int fd = open("/data/mcp_taskid.txt", 0x0000);
			if (fd >= 0) {
				char b[32];
				int n = read(fd, b, (int)sizeof(b) - 1);
				close(fd);
				if (n > 0) {
					b[n] = 0;
					int v = 0;
					for (int i = 0; i + 1 < n; i++) {
						if (b[i] == '0' && (b[i + 1] == 'x' || b[i + 1] == 'X')) {
							for (int j = i + 2; j < n; j++) {
								char c = b[j];
								int d;
								if (c >= '0' && c <= '9') d = c - '0';
								else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
								else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
								else break;
								v = v * 16 + d;
							}
							break;
						}
					}
					task_id = v;
				}
			}
		}
		log_hex("MCP: task id read=", task_id);
		if (task_id <= 0) {
			log_line("MCP: no saved task id");
			return -1;
		}

		/* SceBgftTaskProgress: bits(4) error(4) ... filled by the system */
		unsigned int prog[16];
		memset(prog, 0, sizeof(prog));
		int rv = sceBgftDownloadGetProgress(task_id, prog);
		log_hex("MCP: GetProgress rv=", rv);
		for (int i = 0; i < 16; i++) {
			char msg[0x60];
			char num[12];
			hex32((int)prog[i], num);
			const char* pre = "MCP: prog[";
			char* p = msg;
			while (*pre && p < msg + sizeof(msg) - 1) *p++ = *pre++;
			if (i < 10) *p++ = '0' + i;
			else {
				*p++ = '1';
				*p++ = '0' + (i - 10);
			}
			*p++ = ']';
			*p++ = '=';
			const char* q = num;
			while (*q && p < msg + sizeof(msg) - 1) *p++ = *q++;
			*p = 0;
			log_line(msg);
		}
		notify("MCP: progress queried");
		return 0;
	}
#endif

	/* ---- UNINSTALL-ONLY MODE ----------------------------------------------
	 * uninstall_and_wait is tolerant: a missing app becomes a no-op with a clear
	 * log ("uninstall skipped (app not installed)") and return 0. */
	if (PKG_UNINSTALL_TID[0]) {
		if (!sceAppInstUtilAppUnInstall || !sceAppInstUtilAppExists) {
			log_line("MCP: dlsym uninstall failed");
			notify("MCP: dlsym uninstall failed");
			return -1;
		}
		if (uninstall_and_wait(sceAppInstUtilAppUnInstall, sceAppInstUtilAppExists, PKG_UNINSTALL_TID)) {
			concat_notify("MCP: uninstall failed ", "");
			return -1;
		}
		notify("MCP: app uninstalled");
		return 0;
	}

	log_line("MCP: no active mode (no defines)");
	notify("MCP: payload with no mode");
	return 0;
}
