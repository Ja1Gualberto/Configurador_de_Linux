"""Leitura limitada de imagens estáticas, sem transportar metadados da origem."""

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader

from .security import MAX_IMAGE, Invalid


def decode(data, thumbnail=False):
    fmt = b"png" if data.startswith(b"\x89PNG\r\n\x1a\n") else b"jpeg"
    source = QBuffer()
    source.setData(QByteArray(data))
    source.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(source, fmt)
    reader.setAutoDetectImageFormat(False)
    size = reader.size()
    if not size.isValid() or not 0 < size.width() * size.height() <= 32_000_000:
        raise Invalid("Imagem inválida ou grande demais para revisão.")
    if thumbnail:
        reader.setScaledSize(size.scaled(QSize(240, 120), Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise Invalid("Não foi possível ler a imagem.")
    return image


def clean_png(data):
    original = decode(data).convertToFormat(QImage.Format.Format_RGBA8888)
    # Novo descritor sobre os pixels: não herdar comentários, EXIF ou perfis.
    clean = QImage(original.constBits(), original.width(), original.height(),
                   original.bytesPerLine(), original.format())
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    if not clean.save(out, "PNG") or out.size() > MAX_IMAGE:
        raise Invalid("Recurso normalizado acima do limite.")
    return bytes(out.data())
