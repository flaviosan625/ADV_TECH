"""Serializador PDF nativo (ISO 32000-1) adaptado do motor_pdf próprio, zero MuPDF."""

from __future__ import annotations

import io
import os
import zlib
from pathlib import Path
from typing import Any, BinaryIO, Self

from PIL import Image, ImageOps

PT_POR_MM = 72.0 / 25.4
A4_LARGURA_PT = 210.0 * PT_POR_MM  # ~595.28 pt
A4_ALTURA_PT = 297.0 * PT_POR_MM  # ~841.89 pt


class PdfName(str):
    """Nome PDF normalizado com barra inicial."""

    def __new__(cls, val: str) -> Self:
        s = str(val)
        if not s.startswith("/"):
            s = "/" + s
        return super().__new__(cls, s)


class PdfRef:
    """Referência indireta PDF (ex.: 12 0 R)."""

    __slots__ = ("gen", "num")

    def __init__(self, num: int, gen: int = 0) -> None:
        self.num = int(num)
        self.gen = int(gen)


class PdfString(bytes):
    """String literal PDF."""


class PdfStream:
    """Objeto stream PDF (dicionário + bytes)."""

    def __init__(self, header: dict[PdfName, Any], raw_bytes: bytes) -> None:
        self.header = header
        self.raw_bytes = raw_bytes


def normalizar_imagem_rgb(caminho_ou_img: str | Path | Image.Image) -> tuple[Image.Image, bytes | None]:
    """Carrega imagem aplicando orientação EXIF e normalização para RGB sobre fundo branco."""
    if isinstance(caminho_ou_img, (str, Path)):
        raw_bytes = Path(caminho_ou_img).read_bytes()
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            exif_orig = opened.getexif().get(274, 1)
            fmt = opened.format
            mode = opened.mode
            if fmt == "JPEG" and mode == "RGB" and exif_orig in (None, 1):
                return opened.copy(), raw_bytes
            transposed = ImageOps.exif_transpose(opened)
            return _para_rgb_sem_alfa(transposed), None

    transposed = ImageOps.exif_transpose(caminho_ou_img)
    return _para_rgb_sem_alfa(transposed), None


def _para_rgb_sem_alfa(img: Image.Image) -> Image.Image:
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        fundo = Image.new("RGB", rgba.size, (255, 255, 255))
        fundo.paste(rgba, mask=rgba.split()[3])
        return fundo
    if img.mode != "RGB":
        return img.convert("RGB")
    return img.copy()


class PdfWriter:
    """Montador e gravador de documentos PDF em Python puro (ISO 32000-1)."""

    def __init__(self, versao: str = "1.6") -> None:
        self.versao = versao
        self.objetos: dict[int, Any] = {}
        self._proximo_id = 1
        self.catalogo_id = self.alocar_id()
        self.paginas_id = self.alocar_id()
        self.lista_paginas: list[PdfRef] = []
        self.objetos[self.catalogo_id] = {
            PdfName("/Type"): PdfName("/Catalog"),
            PdfName("/Pages"): PdfRef(self.paginas_id, 0),
        }
        self.info: dict[str, Any] = {
            "/Producer": PdfString(b"ADV_TECH Native PDF Engine (ISO 32000-1)"),
            "/Creator": PdfString(b"ADV_TECH"),
        }

    def alocar_id(self) -> int:
        nid = self._proximo_id
        self._proximo_id += 1
        return nid

    def adicionar_pagina(
        self,
        largura_pt: float,
        altura_pt: float,
        recursos: dict[PdfName, Any],
        conteudo_bytes: bytes,
    ) -> PdfRef:
        """Adiciona uma página ao documento."""
        page_id = self.alocar_id()
        contents_id = self.alocar_id()
        comprimido = zlib.compress(conteudo_bytes, level=6)
        self.objetos[contents_id] = PdfStream(
            {PdfName("/Filter"): PdfName("/FlateDecode"), PdfName("/Length"): len(comprimido)},
            comprimido,
        )
        self.objetos[page_id] = {
            PdfName("/Type"): PdfName("/Page"),
            PdfName("/Parent"): PdfRef(self.paginas_id, 0),
            PdfName("/MediaBox"): [0.0, 0.0, float(largura_pt), float(altura_pt)],
            PdfName("/Resources"): recursos,
            PdfName("/Contents"): PdfRef(contents_id, 0),
        }
        ref_pag = PdfRef(page_id, 0)
        self.lista_paginas.append(ref_pag)
        return ref_pag

    def adicionar_imagem(self, caminho_ou_img: str | Path | Image.Image) -> tuple[PdfRef, int, int]:
        """Adiciona imagem como /XObject /Image preservando JPEG RGB sem EXIF ou comprimindo RGB."""
        im_rgb, jpeg_bytes = normalizar_imagem_rgb(caminho_ou_img)
        w, h = im_rgb.size
        img_id = self.alocar_id()

        if jpeg_bytes is not None:
            hdr = {
                PdfName("/Type"): PdfName("/XObject"),
                PdfName("/Subtype"): PdfName("/Image"),
                PdfName("/Width"): w,
                PdfName("/Height"): h,
                PdfName("/ColorSpace"): PdfName("/DeviceRGB"),
                PdfName("/BitsPerComponent"): 8,
                PdfName("/Filter"): PdfName("/DCTDecode"),
                PdfName("/Length"): len(jpeg_bytes),
            }
            self.objetos[img_id] = PdfStream(hdr, jpeg_bytes)
            return PdfRef(img_id, 0), w, h

        comp = zlib.compress(im_rgb.tobytes(), level=6)
        hdr = {
            PdfName("/Type"): PdfName("/XObject"),
            PdfName("/Subtype"): PdfName("/Image"),
            PdfName("/Width"): w,
            PdfName("/Height"): h,
            PdfName("/ColorSpace"): PdfName("/DeviceRGB"),
            PdfName("/BitsPerComponent"): 8,
            PdfName("/Filter"): PdfName("/FlateDecode"),
            PdfName("/Length"): len(comp),
        }
        self.objetos[img_id] = PdfStream(hdr, comp)
        return PdfRef(img_id, 0), w, h

    def salvar(self, destino: str | os.PathLike[str] | BinaryIO) -> bytes:
        """Serializa o documento PDF final em arquivo ou stream."""
        self.objetos[self.paginas_id] = {
            PdfName("/Type"): PdfName("/Pages"),
            PdfName("/Kids"): list(self.lista_paginas),
            PdfName("/Count"): len(self.lista_paginas),
        }
        info_id = self.alocar_id()
        self.objetos[info_id] = {PdfName(k): v for k, v in self.info.items()}

        buf = io.BytesIO()
        buf.write(f"%PDF-{self.versao}\n".encode("ascii"))
        buf.write(b"%\xe2\xe3\xcf\xd3\n")

        total_objs = max(self.objetos.keys())
        offsets: dict[int, int] = {}
        for num in range(1, total_objs + 1):
            if num not in self.objetos:
                continue
            offsets[num] = buf.tell()
            buf.write(f"{num} 0 obj\n".encode("ascii"))
            self._serializar_objeto(buf, self.objetos[num])
            buf.write(b"\nendobj\n")

        xref_offset = buf.tell()
        buf.write(b"xref\n")
        buf.write(f"0 {total_objs + 1}\n".encode("ascii"))
        buf.write(b"0000000000 65535 f \n")
        for num in range(1, total_objs + 1):
            if num in offsets:
                buf.write(f"{offsets[num]:010d} 00000 n \n".encode("ascii"))
            else:
                buf.write(b"0000000000 00000 f \n")

        trailer = {
            PdfName("/Size"): total_objs + 1,
            PdfName("/Root"): PdfRef(self.catalogo_id, 0),
            PdfName("/Info"): PdfRef(info_id, 0),
        }
        buf.write(b"trailer\n")
        self._serializar_objeto(buf, trailer)
        buf.write(f"\nstartxref\n{xref_offset}\n%%EOF\n".encode("ascii"))

        dados_pdf = buf.getvalue()
        if isinstance(destino, (str, os.PathLike)):
            Path(destino).write_bytes(dados_pdf)
        else:
            destino.write(dados_pdf)
        return dados_pdf

    def _serializar_objeto(self, buf: BinaryIO, obj: Any) -> None:
        if obj is None:
            buf.write(b"null")
        elif isinstance(obj, bool):
            buf.write(b"true" if obj else b"false")
        elif isinstance(obj, (int, float)):
            if isinstance(obj, int) or obj.is_integer():
                buf.write(str(int(obj)).encode("ascii"))
            else:
                buf.write(f"{obj:.6f}".rstrip("0").rstrip(".").encode("ascii"))
        elif isinstance(obj, PdfRef):
            buf.write(f"{obj.num} {obj.gen} R".encode("ascii"))
        elif isinstance(obj, PdfName):
            buf.write(str(obj).encode("ascii"))
        elif isinstance(obj, PdfString):
            escapado = bytearray(b"(")
            for b in obj:
                if b in (0x28, 0x29, 0x5C):
                    escapado.append(0x5C)
                escapado.append(b)
            escapado.append(0x29)
            buf.write(escapado)
        elif isinstance(obj, (bytes, bytearray)):
            buf.write(b"(" + bytes(obj) + b")")
        elif isinstance(obj, str):
            if obj.startswith("/"):
                buf.write(obj.encode("ascii"))
            else:
                limpo = obj.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                buf.write(f"({limpo})".encode("latin1", errors="replace"))
        elif isinstance(obj, list):
            buf.write(b"[")
            for idx, item in enumerate(obj):
                if idx > 0:
                    buf.write(b" ")
                self._serializar_objeto(buf, item)
            buf.write(b"]")
        elif isinstance(obj, dict):
            buf.write(b"<<\n")
            for k, v in obj.items():
                nome_k = str(k) if str(k).startswith("/") else "/" + str(k)
                buf.write(f"  {nome_k} ".encode("ascii"))
                self._serializar_objeto(buf, v)
                buf.write(b"\n")
            buf.write(b">>")
        elif isinstance(obj, PdfStream):
            obj.header[PdfName("/Length")] = len(obj.raw_bytes)
            self._serializar_objeto(buf, obj.header)
            buf.write(b"\nstream\r\n")
            buf.write(obj.raw_bytes)
            buf.write(b"\r\nendstream")
        else:
            buf.write(str(obj).encode("latin1", errors="replace"))
