# Nieruchomości_pl — Analiza cen mieszkań w Polsce (NBP / BaRN)

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://nieruchomoscipl-kgjgmrycqrac4cm7rxzvbf.streamlit.app)

End-to-end pipeline ETL oraz interaktywny dashboard analityczny do badania kwartalnych cen ofertowych i transakcyjnych na rynku pierwotnym i wtórnym w 17 miastach Polski (źródło: Narodowy Bank Polski — baza BaRN).

## Architektura projektu

* `src/etl.py` — pobieranie surowego arkusza `.xlsx` ze strony NBP, dynamiczne wykrywanie nagłówków i bloków tabelarycznych, czyszczenie nazw miast, konwersja kwartałów rzymskich na format daty, transformacja do układu *long* oraz dwuetapowa walidacja integralności danych (*fail-fast*).
* `app.py` — aplikacja webowa w Streamlit + Plotly z filtrowaniem miast i rynków, kafelkami KPI, automatycznym generowaniem wniosków rynkowych, analizą spreadu ofertowo-transakcyjnego oraz rocznej dynamiki cen (YoY %).

## Uruchomienie lokalne

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Pobranie i przetworzenie danych NBP
python src/etl.py

# 2. Uruchomienie dashboardu
streamlit run app.py
