/* Proxy winmm for Ambush under Wine: real-code timeGetTime (no jmp thunk), everything else forwarded. */
#include <windows.h>
static volatile LONGLONG freq;
DWORD WINAPI my_timeGetTime(void){
  LARGE_INTEGER c; LONGLONG f=freq;
  if(!f){LARGE_INTEGER q; QueryPerformanceFrequency(&q); f=freq=q.QuadPart;}
  QueryPerformanceCounter(&c);
  return (DWORD)(c.QuadPart/(f/1000));
}
BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p){ if(r==DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(h); return TRUE; }
