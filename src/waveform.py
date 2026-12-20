
import numpy as np
import pyqtgraph as pg


class WaveformWidget(pg.PlotWidget):
    """
    Visualiza la forma de onda de un AudioSample.

    Permite seleccionar un fragmento mediante
    una región ajustable con el ratón.
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setBackground("#171c22")
        self.setTitle("AUDIO WAVEFORM", color="#36d6c5")
        self.setLabel("bottom", "Tiempo", units="s")
        self.setLabel("left", "Amplitud")

        self.showGrid(x=True, y=True, alpha=0.2)
        self.setYRange(-1.0, 1.0)
        self.setMouseEnabled(x=True, y=False)

        # Curvas de los canales izquierdo y derecho.
        self.left_curve = self.plot(
            pen=pg.mkPen("#36d6c5", width=1)
        )

        self.right_curve = self.plot(
            pen=pg.mkPen("#e5a45b", width=1)
        )

        # Región que podremos ajustar con el ratón.
        self.selection_region = pg.LinearRegionItem(
            values=[0, 1],
            brush=pg.mkBrush(54, 214, 197, 45),
            pen=pg.mkPen("#36d6c5", width=2),
            hoverBrush=pg.mkBrush(54, 214, 197, 75),
            movable=True
        )

        self.selection_region.setZValue(10)
        self.addItem(self.selection_region)

        # Duración del sample actualmente visualizado.
        self.sample_duration = 0.0

    def set_sample(self, sample):

        audio = sample.audio
        sample_rate = sample.sample_rate

        left_channel = audio[:, 0]

        if sample.channels > 1:
            right_channel = audio[:, 1]
        else:
            right_channel = left_channel

        max_points = 2000

        def create_envelope(channel):

            block_size = max(
                1,
                int(np.ceil(len(channel) / max_points))
            )

            usable_length = (
                len(channel) // block_size
            ) * block_size

            blocks = channel[
                :usable_length
            ].reshape(-1, block_size)

            minimum = blocks.min(axis=1)
            maximum = blocks.max(axis=1)

            times = (
                np.arange(len(blocks))
                * block_size
                / sample_rate
            )

            return times, minimum, maximum

        left_time, left_min, left_max = (
            create_envelope(left_channel)
        )

        right_time, right_min, right_max = (
            create_envelope(right_channel)
        )

        left_x = np.repeat(left_time, 3)

        left_y = np.column_stack((
            left_min,
            left_max,
            np.full(len(left_min), np.nan)
        )).ravel()

        right_x = np.repeat(right_time, 3)

        right_y = np.column_stack((
            right_min,
            right_max,
            np.full(len(right_min), np.nan)
        )).ravel()

        self.left_curve.setData(left_x, left_y)
        self.right_curve.setData(right_x, right_y)

        # Guardamos la duración.
        self.sample_duration = sample.duration

        # Inicialmente seleccionamos todo el audio.
        self.selection_region.setRegion(
            [0, sample.duration]
        )

        self.setXRange(
            0,
            sample.duration,
            padding=0.01
        )

    def get_selection(self):
        """
        Devuelve el inicio y el final de la selección
        en segundos.
        """

        start, end = self.selection_region.getRegion()

        # Evitamos salirnos de los límites del audio.
        start = max(0.0, start)

        end = min(
            self.sample_duration,
            end
        )

        return start, end
