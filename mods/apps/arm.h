/* Include this when the linker misses one of these functions. */
/* The compiler also calls these, for structures and 64-bit shifts. */
__attribute__((weak)) void __aeabi_memcpy4(void *to, const void *from, unsigned n) {
    for (unsigned i = 0; i < n; i++)
        ((volatile char *)to)[i] = ((const char *)from)[i];
}
__attribute__((weak)) void __aeabi_memclr4(void *to, unsigned n) {
    for (unsigned i = 0; i < n; i++)
        ((volatile char *)to)[i] = 0;
}
__attribute__((weak)) unsigned long long __aeabi_llsr(unsigned long long n, int by) {
    union { unsigned long long all; unsigned half[2]; } u = {n};
    if (by >= 32)
        u.half[0] = by < 64 ? u.half[1] >> (by - 32) : 0, u.half[1] = 0;
    else if (by)
        u.half[0] = u.half[0] >> by | u.half[1] << (32 - by), u.half[1] >>= by;
    return u.all;
}

/* 64-bit multiplication. The processor can do it, but only outside of Thumb code. */
__asm__(".text\n.arm\n.weak __aeabi_lmul\n.type __aeabi_lmul, %function\n__aeabi_lmul: push {r4, lr}\n umull r4, ip, r0, r2\n mla ip, r1, r2, ip\n"
        " mla r1, r0, r3, ip\n mov r0, r4\n pop {r4, pc}\n.thumb\n");
