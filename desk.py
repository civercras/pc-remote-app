import tkinter as t, ctypes as c
r=t.Tk(); r.title('Escritorio de prueba'); r.attributes('-toolwindow',1); r.geometry('1000x700+0+0'); r.update()
h=int(r.wm_frame(),16); c.windll.user32.SetShellWindow.argtypes=[c.c_void_p]; c.windll.user32.SetShellWindow(h); r.mainloop()
