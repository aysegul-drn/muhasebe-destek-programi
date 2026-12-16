"""FAZ 6 - Şema validasyonu + Mizan (Borç = Alacak) kontrolü. Decimal ile, float YOK."""
from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field, ValidationError, model_validator

class ValidationFailed(Exception):
    def __init__(self, kind: str, errors: list[str]):
        self.kind, self.errors = kind, errors
        super().__init__(f"{kind}: {'; '.join(errors[:3])}")

class CariIn(BaseModel):
    id: int
    kod: str = Field(min_length=1, max_length=20)
    unvan: str = Field(min_length=1, max_length=200)
    vergi_no: str | None = Field(default=None, pattern=r"^\d{10,11}$")

class FaturaIn(BaseModel):
    id: int
    fatura_no: str = Field(min_length=1, max_length=30)
    cari_kod: str = Field(min_length=1, max_length=20)
    tarih: date
    ara_toplam: Decimal = Field(ge=0)
    kdv: Decimal = Field(ge=0)
    toplam: Decimal = Field(ge=0)
    @model_validator(mode="after")
    def _sum(self):
        if self.ara_toplam + self.kdv != self.toplam:
            raise ValueError(f"fatura {self.fatura_no}: ara_toplam+kdv != toplam")
        return self

class SatirIn(BaseModel):
    hesap_kodu: str = Field(pattern=r"^\d{3}(\.\d{2,3})*$")
    aciklama: str = ""
    borc: Decimal = Field(ge=0)
    alacak: Decimal = Field(ge=0)
    @model_validator(mode="after")
    def _one_side(self):
        if self.borc > 0 and self.alacak > 0:
            raise ValueError("yevmiye satırında borç ve alacak aynı anda sıfırdan büyük olamaz")
        if self.borc == 0 and self.alacak == 0:
            raise ValueError("yevmiye satırında borç veya alacak sıfırdan büyük olmalıdır")
        return self

class FisIn(BaseModel):
    id: int
    fis_no: str = Field(min_length=1, max_length=30)
    tarih: date
    aciklama: str = ""
    satirlar: list[SatirIn] = Field(min_length=2)

class PayloadIn(BaseModel):
    v: int
    cariler: list[CariIn]
    faturalar: list[FaturaIn]
    fisler: list[FisIn]

def validate_payload(payload: dict) -> PayloadIn:
    try:
        p = PayloadIn(**payload)
    except ValidationError as e:
        raise ValidationFailed("SEMA_HATASI", [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:20]])
    bad = []
    for f in p.fisler:
        borc, alacak = sum((s.borc for s in f.satirlar), Decimal(0)), sum((s.alacak for s in f.satirlar), Decimal(0))
        if borc != alacak:
            bad.append(f"Fiş {f.fis_no}: Toplam Borç {borc} ≠ Toplam Alacak {alacak}")
    if bad:
        raise ValidationFailed("MIZAN_DENGESIZ", bad)
    return p
