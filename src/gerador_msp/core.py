from __future__ import annotations

import hashlib
import os
import re
from copy import copy
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable

from openpyxl import load_workbook


SHEET_NAME = "Modelo Sem Parar"
METADATA_RE = re.compile(r"^email:[^@\s]+@[^@\s]+\.[^@\s]+$", re.IGNORECASE)
EXPECTED_HEADERS = {
    "Nome da Escola",
    "cod_ent",
    "year",
    "step",
    "grade",
    "shift",
    "monthly_fee",
    "offered_price",
    "discount_percentage",
    "registration_fee",
    "total_seats",
    "offer_type",
    "partnership_type",
    "additional_information",
    "campaign_id",
    "Metadata",
}


class ModelError(ValueError):
    pass


@dataclass(frozen=True)
class ModelInfo:
    path: Path
    metadata_options: tuple[str, ...]
    grades: tuple[str, ...]
    grade_options: tuple["GradeOption", ...]
    shifts: tuple[str, ...]
    years: tuple[int, ...]
    offer_types: tuple[str, ...]
    partnerships: tuple[int, ...]


@dataclass(frozen=True)
class GradeOption:
    step: str
    grade: str

    @property
    def label(self) -> str:
        return f"{self.step} — {self.grade}"


@dataclass(frozen=True)
class Offer:
    step: str
    grade: str
    shift: str
    monthly_fee: float
    discount_percentage: float
    registration_fee: float
    total_seats: int


@dataclass(frozen=True)
class School:
    name: str
    codent: int
    year: int
    offer_type: str
    partnership_type: int
    metadata: str
    offers: tuple[Offer, ...]
    additional_information: str = ""

    @property
    def offer_count(self) -> int:
        return len(self.offers)


@dataclass
class Session:
    model: ModelInfo | None = None
    schools: list[School] = field(default_factory=list)

    @property
    def offer_count(self) -> int:
        return sum(s.offer_count for s in self.schools)

    def set_model(self, path: str | Path) -> ModelInfo:
        info = inspect_model(path)
        self.model = info
        self.schools.clear()
        return info

    def add_school(self, school: School) -> None:
        validate_school(school)
        self.schools.append(school)

    def remove_school(self, index: int) -> School:
        return self.schools.pop(index)

    def generate(self, output_root: str | Path | None = None, now: datetime | None = None) -> Path:
        if self.model is None:
            raise ModelError("Selecione uma planilha modelo válida.")
        if not self.schools:
            raise ModelError("Adicione pelo menos uma escola antes de gerar.")
        return generate_workbook(self.model, self.schools, output_root=output_root, now=now)


def _clean_values(values: Iterable[object]) -> tuple:
    result = []
    for value in values:
        if value is None or str(value).strip() == "":
            continue
        cleaned = value.strip() if isinstance(value, str) else value
        if cleaned not in result:
            result.append(cleaned)
    return tuple(result)


def _int_values(values: Iterable[object]) -> tuple[int, ...]:
    result = []
    for value in values:
        if value is None or str(value).strip() == "":
            continue
        try:
            number = int(float(value))
        except (TypeError, ValueError):
            continue
        if number not in result:
            result.append(number)
    return tuple(result)


def inspect_model(path: str | Path) -> ModelInfo:
    model_path = Path(path).expanduser().resolve()
    if model_path.suffix.lower() != ".xlsx" or not model_path.is_file():
        raise ModelError("Selecione um arquivo .xlsx válido.")

    try:
        wb = load_workbook(model_path, read_only=False, data_only=False)
    except Exception as exc:
        raise ModelError(f"Não foi possível abrir a planilha: {exc}") from exc

    if SHEET_NAME not in wb.sheetnames:
        wb.close()
        raise ModelError(f'A aba "{SHEET_NAME}" não foi encontrada.')

    ws = wb[SHEET_NAME]
    header_map = {str(cell.value).strip(): cell.column for cell in ws[1] if cell.value is not None}
    missing = EXPECTED_HEADERS - set(header_map)
    if missing:
        wb.close()
        raise ModelError("O modelo não possui todas as colunas obrigatórias: " + ", ".join(sorted(missing)))

    metadata_col = header_map["Metadata"]
    metadata_in_offers = _clean_values(
        str(ws.cell(row, metadata_col).value).strip()
        for row in range(2, ws.max_row + 1)
        if ws.cell(row, metadata_col).value is not None
        and METADATA_RE.fullmatch(str(ws.cell(row, metadata_col).value).strip())
    )

    padrao = wb["Padrao"] if "Padrao" in wb.sheetnames else None
    parcerias = wb["Parcerias"] if "Parcerias" in wb.sheetnames else None
    grades = _clean_values(padrao.cell(r, 1).value for r in range(2, padrao.max_row + 1)) if padrao else ()
    shifts = _clean_values(padrao.cell(r, 2).value for r in range(2, padrao.max_row + 1)) if padrao else ()
    years = _int_values(padrao.cell(r, 3).value for r in range(2, padrao.max_row + 1)) if padrao else ()
    offer_types = _clean_values(padrao.cell(r, 9).value for r in range(2, padrao.max_row + 1)) if padrao else ()
    partnerships = _int_values(
        parcerias.cell(r, 1).value
        for r in range(2, parcerias.max_row + 1)
        if parcerias.cell(r, 3).value == "Ativo"
    ) if parcerias else _int_values(padrao.cell(r, 4).value for r in range(2, padrao.max_row + 1)) if padrao else ()
    metadata_in_list = _clean_values(
        str(padrao.cell(r, 6).value).strip()
        for r in range(2, padrao.max_row + 1)
        if padrao.cell(r, 6).value is not None
        and METADATA_RE.fullmatch(str(padrao.cell(r, 6).value).strip())
    ) if padrao else ()
    metadata_options = _clean_values((*metadata_in_offers, *metadata_in_list))
    if not metadata_options:
        wb.close()
        raise ModelError("Não foi encontrado Metadata na planilha selecionada.\nSelecione um modelo válido.")

    grade_options: list[GradeOption] = []
    for grade in grades:
        try:
            option = GradeOption(grade_to_step(str(grade)), str(grade))
        except ModelError:
            continue
        if option not in grade_options:
            grade_options.append(option)
    for number in (1, 2, 3):
        matching = next((str(g) for g in grades if re.search(rf"^{number}\s*[°ºªo]?\s*(?:ano|série)", str(g), re.IGNORECASE)), None)
        grade = matching or f"{number}° ano"
        option = GradeOption("Ensino Médio", grade)
        if option not in grade_options:
            grade_options.append(option)
    wb.close()

    return ModelInfo(
        path=model_path,
        metadata_options=metadata_options,
        grades=grades,
        grade_options=tuple(grade_options),
        shifts=shifts,
        years=years or (datetime.now().year + 1,),
        offer_types=offer_types or ("Normal",),
        partnerships=partnerships,
    )


def grade_to_step(grade: str) -> str:
    normalized = grade.casefold().strip()
    if normalized.startswith("berç") or re.match(r"^g[1-5]\b", normalized):
        return "Educação Infantil"
    match = re.search(r"([1-9])\s*[°ºªo]?\s*(?:ano|série)", normalized)
    if match:
        number = int(match.group(1))
        if number <= 5:
            return "Ensino Fundamental I"
        return "Ensino Fundamental II"
    if "médio" in normalized:
        return "Ensino Médio"
    raise ModelError(f'Não foi possível identificar a etapa da turma "{grade}".')


def validate_school(school: School) -> None:
    if not school.name.strip():
        raise ModelError("Informe o nome da escola.")
    if school.codent <= 0:
        raise ModelError("Informe um Codent numérico válido.")
    if school.year < 2000 or school.year > 2200:
        raise ModelError("Informe um ano letivo válido.")
    if not school.offer_type.strip():
        raise ModelError("Selecione o tipo de oferta.")
    if school.partnership_type <= 0:
        raise ModelError("Selecione o tipo de parceria.")
    if not METADATA_RE.fullmatch(school.metadata.strip()):
        raise ModelError("Selecione um Metadata válido.")
    if not school.offers:
        raise ModelError("Configure pelo menos uma oferta.")
    for offer in school.offers:
        validate_offer(offer)


def validate_offer(offer: Offer) -> None:
    if offer.step not in {"Educação Infantil", "Ensino Fundamental I", "Ensino Fundamental II", "Ensino Médio"}:
        raise ModelError(f'Etapa inválida para a turma "{offer.grade}".')
    if not offer.grade.strip() or not offer.shift.strip():
        raise ModelError("Toda oferta precisa de turma e turno.")
    if offer.monthly_fee < 0 or offer.registration_fee < 0:
        raise ModelError("Mensalidade e matrícula não podem ser negativas.")
    if not 0 <= offer.discount_percentage <= 100:
        raise ModelError("O desconto deve estar entre 0 e 100.")
    if offer.total_seats <= 0:
        raise ModelError("Informe uma quantidade de vagas maior que zero.")


def resolve_desktop() -> Path:
    override = os.environ.get("MSP_DESKTOP_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                raw, _ = winreg.QueryValueEx(key, "Desktop")
                desktop = Path(os.path.expandvars(raw)).expanduser()
                if desktop:
                    return desktop.resolve()
        except OSError:
            pass
    candidates = [Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop", Path.home() / "OneDrive" / "Área de Trabalho"]
    return next((p.resolve() for p in candidates if p.exists()), candidates[0].resolve())


def _copy_row_style(ws, source_row: int, target_row: int, start_col: int = 1, end_col: int = 17) -> None:
    for col in range(start_col, end_col + 1):
        source = ws.cell(source_row, col)
        target = ws.cell(target_row, col)
        if source.has_style:
            target._style = copy(source._style)
        if source.number_format:
            target.number_format = source.number_format
        if source.alignment:
            target.alignment = copy(source.alignment)
        if source.protection:
            target.protection = copy(source.protection)
    if source_row in ws.row_dimensions:
        ws.row_dimensions[target_row].height = ws.row_dimensions[source_row].height


def _safe_filename(school_count: int, timestamp: datetime) -> str:
    noun = "escola" if school_count == 1 else "escolas"
    return f"MSP_{school_count}_{noun}_{timestamp:%Y%m%d_%H%M%S}.xlsx"


def generate_workbook(
    model: ModelInfo,
    schools: Iterable[School],
    output_root: str | Path | None = None,
    now: datetime | None = None,
) -> Path:
    school_list = list(schools)
    if not school_list:
        raise ModelError("Adicione pelo menos uma escola antes de gerar.")
    for school in school_list:
        validate_school(school)

    destination_dir = Path(output_root).resolve() if output_root else resolve_desktop() / "MSPoutput"
    destination_dir.mkdir(parents=True, exist_ok=True)
    timestamp = now or datetime.now()
    destination = destination_dir / _safe_filename(len(school_list), timestamp)
    suffix = 2
    while destination.exists():
        destination = destination.with_name(f"{destination.stem}_{suffix}{destination.suffix}")
        suffix += 1

    wb = load_workbook(model.path, data_only=False)
    ws = wb[SHEET_NAME]
    metadata_col = next(cell.column for cell in ws[1] if str(cell.value).strip() == "Metadata")
    last_template_row = max(ws.max_row, 2)
    for row in range(2, last_template_row + 1):
        for col in range(2, metadata_col + 1):
            ws.cell(row, col).value = None

    output_rows = []
    for school in school_list:
        for offer in school.offers:
            output_rows.append([
                    None,
                    school.name.strip(),
                    school.codent,
                    school.year,
                    offer.step,
                    offer.grade,
                    offer.shift,
                    offer.monthly_fee,
                    None,
                    offer.discount_percentage,
                    offer.registration_fee,
                    offer.total_seats,
                    school.offer_type,
                    school.partnership_type,
                    school.additional_information.strip() or None,
                    None,
                    school.metadata,
                ])

    for index, values in enumerate(output_rows, start=2):
        if index > last_template_row:
            _copy_row_style(ws, 2, index)
        for col, value in enumerate(values, start=1):
            if col == 1:
                continue
            ws.cell(index, col).value = value

    wb.calculation.fullCalcOnLoad = True
    wb.calculation.forceFullCalc = True
    wb.calculation.calcMode = "auto"
    temp_path = destination.with_suffix(".tmp.xlsx")
    wb.save(temp_path)
    wb.close()
    os.replace(temp_path, destination)
    return destination


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def open_folder(path: str | Path) -> None:
    folder = str(Path(path).resolve())
    if os.name == "nt":
        os.startfile(folder)  # type: ignore[attr-defined]
    else:
        raise OSError("Abrir pasta está disponível somente no Windows.")
