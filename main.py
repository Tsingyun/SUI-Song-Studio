import sys
from multiprocessing import freeze_support

if __name__=='__main__':
    freeze_support()
    if len(sys.argv)==3 and sys.argv[1]=='--worker':
        from studio.export import worker
        worker(sys.argv[2])
    else:
        from PySide6.QtWidgets import QApplication
        from studio.window import Window
        app=QApplication(sys.argv)
        from PySide6.QtCore import Qt
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
        app.setStyle('Fusion')
        app.setOrganizationName('SUI')
        app.setApplicationName('SUI Song Studio')
        if len(sys.argv)==4 and sys.argv[1]=='--smoke':
            from studio.smoke import run
            run(app,*sys.argv[2:])
        else:
            window=Window()
            window.show()
            sys.exit(app.exec())

