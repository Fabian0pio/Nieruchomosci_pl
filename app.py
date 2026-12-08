from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st
from src.etl import run_etl

DATA_PATH = Path("data/processed/nbp_ceny_mieszkan_clean.csv")

st.set_page_config(page_title="Ceny mieszkań NBP", layout="wide")


@st.cache_data
def load_data(filepath: Path = DATA_PATH) -> pd.DataFrame:
    if not filepath.exists():
        raise FileNotFoundError(
            f"Brak pliku {filepath}. Uruchom najpierw: python src/etl.py"
        )
    return pd.read_csv(filepath, parse_dates=["data"])


def prepare_analytics_table(df_filtered: pd.DataFrame) -> pd.DataFrame:
    """Oblicza spread ofertowo-transakcyjny oraz zmianę r/r (YoY) dla wybranego rynku."""
    pivoted = (
        df_filtered.pivot_table(
            index=["data", "kwartal", "miasto"],
            columns="typ_ceny",
            values="cena_m2",
        )
        .reset_index()
        .sort_values(["miasto", "data"])
    )

    pivoted["spread_pln"] = pivoted["ofertowa"] - pivoted["transakcyjna"]
    pivoted["spread_pct"] = (pivoted["spread_pln"] / pivoted["transakcyjna"]) * 100

    # Zmiana r/r (4 kwartały wstecz w obrębie każdego miasta)
    pivoted["yoy_transakcyjna_pct"] = (
        pivoted.groupby("miasto")["transakcyjna"].pct_change(periods=4) * 100
    )
    return pivoted


def generate_market_insights(
    df_filtered: pd.DataFrame, latest_date: pd.Timestamp, latest_quarter: str
) -> list[str]:
    """Tworzy listę krótkich wniosków tekstowych dla ostatniego kwartału."""
    latest_trans = df_filtered.loc[
        (df_filtered["data"] == latest_date) & (df_filtered["typ_ceny"] == "transakcyjna")
    ].sort_values("cena_m2", ascending=False)

    latest_offer = df_filtered.loc[
        (df_filtered["data"] == latest_date) & (df_filtered["typ_ceny"] == "ofertowa")
    ]

    if latest_trans.empty:
        return ["Brak danych transakcyjnych dla wybranego okresu."]

    insights: list[str] = []

    max_row = latest_trans.iloc[0]
    min_row = latest_trans.iloc[-1]

    if len(latest_trans) > 1:
        diff_pln = float(max_row["cena_m2"]) - float(min_row["cena_m2"])
        insights.append(
            f"**Rozpiętość cenowa ({latest_quarter}):** Najdrożej jest w mieście **{max_row['miasto']}** "
            f"({float(max_row['cena_m2']):,.0f} zł/m²), a najtaniej w mieście **{min_row['miasto']}** "
            f"({float(min_row['cena_m2']):,.0f} zł/m²) — różnica wynosi **{diff_pln:,.0f} zł/m²**."
        )
    else:
        insights.append(
            f"**Poziom cen ({latest_quarter}):** Średnia cena transakcyjna w mieście **{max_row['miasto']}** "
            f"wyniosła **{float(max_row['cena_m2']):,.0f} zł/m²**."
        )

    offer_subset = latest_offer.loc[:, ["miasto", "cena_m2"]]
    trans_subset = latest_trans.loc[:, ["miasto", "cena_m2"]]
    merged = offer_subset.merge(
        trans_subset,
        on="miasto",
        suffixes=("_off", "_trans"),
    )

    if not merged.empty:
        merged["spread_pct"] = (
            (merged["cena_m2_off"] - merged["cena_m2_trans"]) / merged["cena_m2_trans"]
        ) * 100
        top_spread = merged.sort_values("spread_pct", ascending=False).iloc[0]
        insights.append(
            f"**Największe zawyżenie cen w ogłoszeniach:** W mieście **{top_spread['miasto']}** "
            f"ceny ofertowe są wyższe od transakcyjnych średnio o **{float(top_spread['spread_pct']):.1f}%** "
            f"({float(top_spread['cena_m2_off']):,.0f} vs {float(top_spread['cena_m2_trans']):,.0f} zł/m²)."
        )

    return insights


def generate_spread_insights(
    df_analytics: pd.DataFrame, latest_date: pd.Timestamp, latest_quarter: str
) -> list[str]:
    """Generuje wnioski dla wykresu spreadu ofertowo-transakcyjnego."""
    latest = (
        df_analytics.loc[df_analytics["data"] == latest_date]
        .dropna(subset=["spread_pct"])
        .sort_values("spread_pct", ascending=False)
    )
    if latest.empty:
        return ["Brak kompletnych danych do obliczenia spreadu w ostatnim kwartale."]

    insights: list[str] = []
    max_row = latest.iloc[0]
    min_row = latest.iloc[-1]

    insights.append(
        f"**Największe pole do negocjacji ({latest_quarter}):** W mieście **{max_row['miasto']}** "
        f"ceny ofertowe przewyższają transakcyjne o **{float(max_row['spread_pct']):.1f}%** "
        f"(różnica **{float(max_row['spread_pln']):,.0f} zł/m²**)."
    )

    if len(latest) > 1:
        insights.append(
            f"**Najbardziej rynkowe wyceny ({latest_quarter}):** Najmniejszy rozjazd między ogłoszeniami "
            f"a aktami notarialnymi odnotowano w mieście **{min_row['miasto']}** — "
            f"**{float(min_row['spread_pct']):.1f}%** (**{float(min_row['spread_pln']):,.0f} zł/m²**)."
        )

    return insights


def generate_yoy_insights(
    df_analytics: pd.DataFrame, latest_date: pd.Timestamp, latest_quarter: str
) -> list[str]:
    """Generuje wnioski dla wykresu rocznej dynamiki cen (YoY %)."""
    latest = (
        df_analytics.loc[df_analytics["data"] == latest_date]
        .dropna(subset=["yoy_transakcyjna_pct"])
        .sort_values("yoy_transakcyjna_pct", ascending=False)
    )
    if latest.empty:
        return ["Brak danych do obliczenia dynamiki r/r dla ostatniego kwartału."]

    insights: list[str] = []
    leader = latest.iloc[0]
    slowest = latest.iloc[-1]

    leader_val = float(leader["yoy_transakcyjna_pct"])
    slowest_val = float(slowest["yoy_transakcyjna_pct"])

    direction = "wzrosły" if leader_val >= 0 else "spadły"
    insights.append(
        f"**Najsilniejsza dynamika r/r ({latest_quarter}):** W mieście **{leader['miasto']}** "
        f"ceny transakcyjne {direction} o **{leader_val:+.1f}%** względem analogicznego kwartału rok wcześniej."
    )

    if len(latest) > 1:
        insights.append(
            f"**Najniższa dynamika r/r ({latest_quarter}):** Najwolniej zmieniały się ceny "
            f"w mieście **{slowest['miasto']}** (**{slowest_val:+.1f}%** r/r)."
        )

    return insights


def main() -> None:
    st.title("Analiza cen mieszkań w Polsce (dane NBP / BaRN)")

    with st.expander("Jak czytać te dane? (Słownik pojęć i metodologia NBP)", expanded=False):
        st.markdown(
            """
            * **Źródło danych:** Baza cen nieruchomości mieszkaniowych **BaRN** publikowana kwartalnie przez Narodowy Bank Polski. Wartości to **średnie ceny za 1 m²** (nie pojedyncze transakcje).
            * **Cena ofertowa:** Średnia cena z ogłoszeń sprzedaży (oczekiwania sprzedających / deweloperów).
            * **Cena transakcyjna:** Średnia realna cena z zawartych aktów notarialnych (faktycznie zapłacona kwota).
            * **Spread ofertowo-transakcyjny (%):** O ile procent cena z ogłoszenia przewyższa realną cenę z aktu notarialnego. Wysoki spread oznacza dużą przestrzeń do negocjacji.
            * **Dynamika r/r (YoY %):** Procentowa zmiana ceny względem **tego samego kwartału rok wcześniej** (eliminuje sezonowość rynku).
            """
        )

    try:
        df = load_data()
    except FileNotFoundError as exc:
        st.error(str(exc))
        st.stop()

    # Pasek boczny z filtrami
    st.sidebar.header("Filtry")
    cities_only = df.loc[~df["czy_agregat"], "miasto"].unique()
    selected_cities = st.sidebar.multiselect(
        "Wybierz miasta:",
        options=sorted(cities_only),
        default=["Łódź", "Warszawa", "Kraków"],
    )

    selected_market = st.sidebar.radio(
        "Rynek:",
        options=["pierwotny", "wtórny"],
        index=1,
    )

    st.sidebar.divider()
    if st.sidebar.button("Pobierz najnowsze dane z NBP"):
        with st.spinner("Pobieranie i walidacja arkusza NBP..."):
            try:
                run_etl(fetch_latest=True)
                st.cache_data.clear()
                st.rerun()
            except Exception as exc:
                st.sidebar.error(f"Błąd aktualizacji: {exc}")

    if not selected_cities:
        st.warning("Wybierz przynajmniej jedno miasto w panelu po lewej.")
        st.stop()

    df_filtered = df.loc[
        (df["miasto"].isin(selected_cities)) & (df["rynek"] == selected_market)
    ]

    # Kafelki KPI dla ostatniego dostępnego kwartału
    latest_date = pd.Timestamp(df_filtered["data"].max())
    latest_quarter = str(df_filtered.loc[df_filtered["data"] == latest_date, "kwartal"].iloc[0])
    st.subheader(f"Ostatni kwartał w danych: {latest_quarter}")

    cols = st.columns(len(selected_cities))
    for idx, city in enumerate(selected_cities):
        city_latest = df_filtered.loc[
            (df_filtered["miasto"] == city)
            & (df_filtered["data"] == latest_date)
            & (df_filtered["typ_ceny"] == "transakcyjna")
        ]
        if not city_latest.empty:
            price = float(city_latest["cena_m2"].iloc[0])
            cols[idx].metric(
                label=f"{city} (transakcyjna)",
                value=f"{price:,.0f} zł/m²".replace(",", " "),
            )

    st.markdown("### Kluczowe wnioski dla wybranych miast")
    for insight in generate_market_insights(df_filtered, latest_date, latest_quarter):
        st.info(insight.replace(",", " "))

    # Wykres główny: ofertowa vs transakcyjna w czasie
    fig = px.line(
        df_filtered,
        x="data",
        y="cena_m2",
        color="miasto",
        line_dash="typ_ceny",
        markers=True,
        color_discrete_sequence=px.colors.qualitative.Vivid,
        labels={
            "data": "Kwartał",
            "cena_m2": "Cena [PLN/m²]",
            "miasto": "Miasto",
            "typ_ceny": "Typ ceny",
        },
        title=f"Ceny ofertowe (przerywana) i transakcyjne (ciągła) — rynek {selected_market}",
    )
    fig.update_traces(line=dict(width=3))
    fig.update_layout(hovermode="x unified")
    st.plotly_chart(fig, use_container_width=True)

    df_analytics = prepare_analytics_table(df_filtered)

    tab_spread, tab_yoy, tab_raw = st.tabs(
        ["Spread ofertowo-transakcyjny", "Dynamika rok do roku (r/r)", "Tabela danych"]
    )

    with tab_spread:
        fig_spread = px.line(
            df_analytics,
            x="data",
            y="spread_pct",
            color="miasto",
            markers=True,
            color_discrete_sequence=px.colors.qualitative.Vivid,
            labels={
                "data": "Kwartał",
                "spread_pct": "Spread [%]",
                "miasto": "Miasto",
            },
            title="O ile % cena ofertowa przewyższa cenę transakcyjną",
        )
        fig_spread.update_traces(line=dict(width=3))
        fig_spread.add_hline(y=0, line_dash="dot", line_color="gray")
        fig_spread.update_layout(hovermode="x unified")
        st.plotly_chart(fig_spread, use_container_width=True)

        st.markdown("#### Wnioski ze spreadu ofertowo-transakcyjnego")
        for insight in generate_spread_insights(df_analytics, latest_date, latest_quarter):
            st.info(insight.replace(",", " "))

    with tab_yoy:
        fig_yoy = px.bar(
            df_analytics.dropna(subset=["yoy_transakcyjna_pct"]),
            x="data",
            y="yoy_transakcyjna_pct",
            color="miasto",
            barmode="group",
            color_discrete_sequence=px.colors.qualitative.Vivid,
            labels={
                "data": "Kwartał",
                "yoy_transakcyjna_pct": "Zmiana r/r [%]",
                "miasto": "Miasto",
            },
            title="Roczna dynamika cen transakcyjnych (YoY %)",
        )
        fig_yoy.update_layout(hovermode="x unified")
        st.plotly_chart(fig_yoy, use_container_width=True)

        st.markdown("#### Wnioski z rocznej dynamiki cen (YoY)")
        for insight in generate_yoy_insights(df_analytics, latest_date, latest_quarter):
            st.info(insight.replace(",", " "))

    with tab_raw:
        st.dataframe(
            df_analytics.sort_values(["data", "miasto"], ascending=[False, True]),
            use_container_width=True,
            hide_index=True,
        )


if __name__ == "__main__":
    main()
