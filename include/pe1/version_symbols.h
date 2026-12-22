#ifndef PE1_VERSION_SYMBOLS_H
#define PE1_VERSION_SYMBOLS_H

/* Address-named symbols shared by the USA and JP sources.
 *
 * The sources spell a symbol whose role is not established with its USA
 * address. JP has the same object elsewhere, and the link pins an unresolved
 * D_/func_ name to the address in the name, so JP must refer to its own label.
 * No value on the right may also be a key: macros are expanded again. */
#ifdef VERSION_JP
#define D_8009B750    D_8009B218
#define D_8009B754    D_8009B21C
#define D_8009B760    D_8009B228
#define D_800A636C    D_800A5E2C
#define D_800B1640    D_800B1100
#define D_800B1644    D_800B1104
#define D_800B6914    D_800B63D4
#define D_800C2258    D_800C1D18
#define D_800E21A8    D_800E1C68
#define D_800F32D8    D_800F2D98
#define D_800F336C    D_800F2E2C
#define D_800F3374    D_800F2E34
#define D_800F3418    D_800F2ED8
#define D_8010BD00    D_8010B7C0
#define D_80120D08    D_801207C8
#define func_80121A00 func_801214C0
#define func_80122040 func_80121B00
#define func_801223A8 func_80121E68
#define func_8012462C func_8012422C
#define func_8012562C func_8012522C
#define jtbl_800A34C8 jtbl_800A2F88
#define jtbl_800A34CC jtbl_800A2F8C
#endif

/* Entry points of the menu_memcard overlay window that main calls. The JP
 * address of OpenVideo is the USA address of InitVideoBuffers, so an address
 * spelling would be ambiguous. */
#ifdef VERSION_JP
#define MenuCardWindow_InitVideoBuffers func_80121184
#define MenuCardWindow_OpenVideo        func_801216C4
#else
#define MenuCardWindow_InitVideoBuffers func_801216C4
#define MenuCardWindow_OpenVideo        func_80121C04
#endif

#endif /* PE1_VERSION_SYMBOLS_H */
