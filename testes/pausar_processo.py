"""Para provas: congela um processo por N segundos (como um PC que engasga) e solta.
Uso: python testes/pausar_processo.py <pid> <segundos>"""
import ctypes, sys, time
pid, seg = int(sys.argv[1]), float(sys.argv[2])
k, nt = ctypes.windll.kernel32, ctypes.windll.ntdll
k.OpenProcess.restype = ctypes.c_void_p
h = ctypes.c_void_p(k.OpenProcess(0x0800, False, pid))   # PROCESS_SUSPEND_RESUME
if not h.value: sys.exit(f"não abriu o processo {pid}")
nt.NtSuspendProcess(h); time.sleep(seg); nt.NtResumeProcess(h); k.CloseHandle(h)
print(f"processo {pid} congelado por {seg} s")
