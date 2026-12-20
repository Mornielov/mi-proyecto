
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.sample_catalog import load_instrument
from src.sample_pad import SamplePad
from src.audio_engine import AudioEngine


project_folder = Path(__file__).resolve().parent.parent
samples_folder = project_folder / "samples"

app = QApplication(sys.argv)

instrument = load_instrument(samples_folder)
audio_engine = AudioEngine()

window = SamplePad(instrument, audio_engine)
window.resize(480, 420)
window.show()

exit_code = app.exec()

audio_engine.stop()

sys.exit(exit_code)
