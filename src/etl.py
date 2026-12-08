from pathlib import Path
import re
import pandas as pd

RAW_NBP_PATH = Path("data/raw/nbp_ceny_mieszkan.xlsx")
ROMAN_TO_MONTH = {"I": "01", "II": "04", "III": "07", "IV": "10"}
PROCESSED_NBP_PATH = Path("data/processed/nbp_ceny_mieszkan_clean.csv")
AGGREGATE_NAMES = {"7 miast", "10 miast", "6 miast bez Warszawy"}


def find_header_row(filepath: Path, sheet_name: str) -> int:
    """Znajduje indeks wiersza zawierającego nagłówek 'Kwartał'."""
    df_top = pd.read_excel(filepath, sheet_name=sheet_name, header=None, nrows=15)
    for idx in range(len(df_top)):
        row_values = df_top.iloc[idx].astype(str).str.strip().tolist()
        if "Kwartał" in row_values:
            return idx
    raise ValueError(f"Nie znaleziono nagłówka 'Kwartał' w arkuszu '{sheet_name}'.")


def parse_quarter_to_date(q_str: str) -> pd.Timestamp:
    """Zamienia tekst typu 'III 2006' na Timestamp('2006-07-01')."""
    roman, year = str(q_str).strip().split()
    if roman not in ROMAN_TO_MONTH:
        raise ValueError(f"Nieznany kwartał: '{q_str}'")
    return pd.Timestamp(f"{year}-{ROMAN_TO_MONTH[roman]}-01")


def extract_blocks_from_sheet(
    filepath: Path, sheet_name: str, market_label: str
) -> list[pd.DataFrame]:
    """Dynamicznie wycina bloki od 'Kwartał' do pustej kolumny lub kolejnego 'Kwartału'."""
    header_row = find_header_row(filepath, sheet_name)
    df_raw = pd.read_excel(filepath, sheet_name=sheet_name, header=header_row)
    cols = list(df_raw.columns)

    quarter_indices = [
        i for i, col in enumerate(cols) if str(col).strip().startswith("Kwartał")
    ]

    price_types = ["ofertowa", "transakcyjna"]
    extracted_blocks: list[pd.DataFrame] = []

    for block_idx, start_col in enumerate(quarter_indices[:2]):
        end_col = start_col + 1
        while end_col < len(cols):
            col_name = str(cols[end_col]).strip()
            if col_name.startswith("Unnamed:") or col_name.startswith("Kwartał"):
                break
            end_col += 1

        df_block = df_raw.iloc[:, start_col:end_col].copy()

        # Usuwamy gwiazdki oraz dopiski '.1', '.2' generowane przez Pandas przy duplikatach
        clean_cols = ["Kwartał"] + [
            re.sub(r"\.\d+$", "", str(c).replace("*", "").strip())
            for c in df_block.columns[1:]
        ]

        # Bramka 1: w obrębie jednego bloku nazwy kolumn muszą być unikalne
        if len(clean_cols) != len(set(clean_cols)):
            raise ValueError(
                f"Wykryto zduplikowane kolumny w bloku '{sheet_name}' ({price_types[block_idx]}): {clean_cols}"
            )

        df_block.columns = clean_cols
        df_block = df_block.dropna(subset=["Kwartał"]).copy()
        df_block["typ_ceny"] = price_types[block_idx]
        df_block["rynek"] = market_label
        extracted_blocks.append(df_block)

    return extracted_blocks


def build_clean_dataset(filepath: Path = RAW_NBP_PATH) -> pd.DataFrame:
    """Łączy rynek pierwotny i wtórny w jedną czystą tabelę w formacie long."""
    if not filepath.exists():
        raise FileNotFoundError(f"Brak pliku {filepath}.")

    sheets = {"Rynek pierwotny": "pierwotny", "Rynek wtórny": "wtórny"}
    all_long_blocks: list[pd.DataFrame] = []

    for sheet_name, market_label in sheets.items():
        for df_block in extract_blocks_from_sheet(filepath, sheet_name, market_label):
            df_long = df_block.melt(
                id_vars=["Kwartał", "typ_ceny", "rynek"],
                var_name="miasto",
                value_name="cena_m2",
            )
            all_long_blocks.append(df_long)

    df_all = pd.concat(all_long_blocks, ignore_index=True)
    df_all["data"] = df_all["Kwartał"].apply(parse_quarter_to_date)
    df_all["cena_m2"] = pd.to_numeric(df_all["cena_m2"], errors="coerce")

    df_clean = (
        df_all.dropna(subset=["cena_m2"])
        .rename(columns={"Kwartał": "kwartal"})
        .assign(
            czy_agregat=lambda d: d["miasto"].isin(AGGREGATE_NAMES),
            cena_m2=lambda d: d["cena_m2"].round(2),
        )
        .loc[:, ["data", "kwartal", "rynek", "typ_ceny", "miasto", "czy_agregat", "cena_m2"]]
        .sort_values(["miasto", "rynek", "typ_ceny", "data"])
        .reset_index(drop=True)
    )

    # Bramka 2: walidacja unikalności klucza głównego (bez sprawdzania ceny, żeby nie wyciąć identycznych cen w różnych miastach)
    key_cols = ["data", "rynek", "typ_ceny", "miasto"]
    duplicates = df_clean[df_clean.duplicated(subset=key_cols, keep=False)]
    if not duplicates.empty:
        raise ValueError(
            f"Krytyczny błąd integralności! Znaleziono {len(duplicates)} zduplikowanych wierszy "
            f"dla klucza {key_cols}:\n{duplicates.head(10)}"
        )

    return df_clean


def run_etl(
    input_path: Path = RAW_NBP_PATH, output_path: Path = PROCESSED_NBP_PATH
) -> pd.DataFrame:
    df_clean = build_clean_dataset(input_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df_clean.to_csv(output_path, index=False)
    print(f"Zapisano {len(df_clean)} wierszy do: {output_path}")
    return df_clean


if __name__ == "__main__":
    df = run_etl()
    cities = sorted(df[~df["czy_agregat"]]["miasto"].unique())
    print(f"\nLiczba unikalnych miast (bez agregatów): {len(cities)}")
    print(cities)
