from PySide6.QtCore import QObject, Signal, Slot


class CaptureWorker(QObject):
    completed = Signal(int, str, object, str)

    def __init__(self):
        super().__init__()
        self.engine = None

    @Slot(int, str, object)
    def execute(self, token: int, operation: str, arguments: object):
        try:
            if self.engine is None:
                from .mac_capture import MacEngine
                self.engine = MacEngine()
            if operation == "windows":
                result = self.engine.windows()
            else:
                result = self.engine.capture_and_read(*arguments)
            self.completed.emit(token, operation, result, "")
        except Exception as error:
            self.completed.emit(token, operation, None, str(error))
