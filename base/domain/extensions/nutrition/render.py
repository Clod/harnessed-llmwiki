"""The output tables of the nutrition tools, in English and Spanish.

The post-processing appends each table to the answer verbatim
(`domain/chat/postprocess.py`, `advisory_table`), so the user reads the figures
that the code computed. Figures are rounded to two decimals; shares to one.
"""

from __future__ import annotations

from datetime import date

from .calculations import Food, MealTotals, ShareRow

METRIC_LABELS = {
    "en": {"energy": "Energy", "protein": "Protein", "fibre": "Fibre", "iron": "Iron",
           "calcium": "Calcium", "potassium": "Potassium", "vitamin_c": "Vitamin C",
           "vitamin_d": "Vitamin D"},
    "es": {"energy": "Energía", "protein": "Proteína", "fibre": "Fibra", "iron": "Hierro",
           "calcium": "Calcio", "potassium": "Potasio", "vitamin_c": "Vitamina C",
           "vitamin_d": "Vitamina D"},
}

TEXT = {
    "en": {
        "meal_title": "**Meal totals**",
        "food": "Food", "grams": "Grams", "total": "**Total**",
        "missing": "{metric}: the table of {foods} has no value; the total leaves {them} out.",
        "rank_title": "**Foods with the most {metric} per {per}**",
        "rank": "#", "per_value": "{metric} per {per}",
        "grams_title": "**Grams of {food} for {target} {unit} of {metric}**",
        "grams_line": "{food} has {value} {unit} of {metric} per 100 g: {target} ÷ {value} × 100 = **{grams} g**.",
        "share_title": "**{metric} in {grams} g of {food}**",
        "share_line": "{grams} g of {food} contain **{amount} {unit}** of {metric}.",
        "recommended_title": "**Recommended daily amount of {metric}**",
        "life_stage": "Life stage", "recommended": "Recommended amount ({unit})", "share": "Share",
        "sources": "Data: {files}.",
        "as_of": "{file} (as of {as_of})",
        "warning": ("These are general reference amounts from the NIH Office of Dietary "
                    "Supplements, not medical advice. Ask a health professional about your own needs."),
    },
    "es": {
        "meal_title": "**Totales de la comida**",
        "food": "Alimento", "grams": "Gramos", "total": "**Total**",
        "missing": "{metric}: la tabla de {foods} no tiene el valor; el total no {them} incluye.",
        "rank_title": "**Alimentos con más {metric} por {per}**",
        "rank": "#", "per_value": "{metric} por {per}",
        "grams_title": "**Gramos de {food} para {target} {unit} de {metric}**",
        "grams_line": "{food} tiene {value} {unit} de {metric} cada 100 g: {target} ÷ {value} × 100 = **{grams} g**.",
        "share_title": "**{metric} en {grams} g de {food}**",
        "share_line": "{grams} g de {food} contienen **{amount} {unit}** de {metric}.",
        "recommended_title": "**Cantidad diaria recomendada de {metric}**",
        "life_stage": "Etapa de la vida", "recommended": "Cantidad recomendada ({unit})", "share": "Porcentaje",
        "sources": "Datos: {files}.",
        "as_of": "{file} (al {as_of})",
        "warning": ("Estas son cantidades de referencia generales de la Oficina de Suplementos "
                    "Dietéticos de los NIH, no un consejo médico. Consultá a un profesional de la "
                    "salud sobre tus propias necesidades."),
    },
}


def _lang(language: str) -> str:
    return language if language in TEXT else "en"


def number(value: float) -> str:
    """`value` rounded to two decimals, without trailing zeros: 242.0 → "242"."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def metric_label(metric: str, language: str) -> str:
    return METRIC_LABELS[_lang(language)].get(metric, metric)


def _inline(label: str) -> str:
    """A metric label inside a sentence: "Vitamin C" → "vitamin C"."""
    return label[:1].lower() + label[1:]


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|",
            *("| " + " | ".join(row) + " |" for row in rows)]


def sources_line(files: list[tuple[str, date]], language: str) -> str:
    t = TEXT[_lang(language)]
    return t["sources"].format(files="; ".join(
        t["as_of"].format(file=f"datasets/{name}.md", as_of=as_of.isoformat()) for name, as_of in files
    ))


def _files(foods: list[Food]) -> list[tuple[str, date]]:
    return list(dict.fromkeys((f.category, f.as_of) for f in foods))


def render_meal(result: MealTotals, language: str) -> str:
    t = TEXT[_lang(language)]
    header = [t["food"], t["grams"]] + [
        f"{metric_label(m, language)} ({result.units[m]})" for m in result.metrics
    ]
    rows = [
        [line.food.name, number(line.grams)]
        + ["—" if (amount := line.amounts[m]) is None else number(amount) for m in result.metrics]
        for line in result.lines
    ]
    rows.append([t["total"], number(sum(line.grams for line in result.lines))]
                + [f"**{number(result.totals[m])}**" for m in result.metrics])
    out = [t["meal_title"], "", *_table(header, rows), ""]
    for metric, foods in result.missing.items():
        them = ("it" if len(foods) == 1 else "them") if _lang(language) == "en" else ("lo" if len(foods) == 1 else "los")
        out.append(t["missing"].format(metric=metric_label(metric, language), foods=", ".join(foods), them=them))
    if result.missing:
        out.append("")
    out.append(sources_line(_files([line.food for line in result.lines]), language))
    return "\n".join(out)


def render_ranking(ranked: list[tuple[Food, float]], metric: str, unit: str, per: str, language: str) -> str:
    t = TEXT[_lang(language)]
    label = metric_label(metric, language)
    header = [t["rank"], t["food"], t["per_value"].format(metric=f"{label} ({unit})", per=per)]
    rows = [[str(i), food.name, number(value)] for i, (food, value) in enumerate(ranked, 1)]
    return "\n".join([t["rank_title"].format(metric=_inline(label), per=per), "", *_table(header, rows), "",
                      sources_line(_files([food for food, _ in ranked]), language)])


def render_grams(food: Food, metric: str, target: float, grams: float, language: str) -> str:
    t = TEXT[_lang(language)]
    label, unit = metric_label(metric, language), food.units[metric]
    return "\n".join([
        t["grams_title"].format(food=food.name, target=number(target), unit=unit, metric=_inline(label)),
        "",
        t["grams_line"].format(food=food.name, value=number(food.values[metric]), unit=unit,
                               metric=_inline(label), target=number(target), grams=number(grams)),
        "",
        sources_line(_files([food]), language),
    ])


def render_share(food: Food, grams: float, nutrient: str, amount: float, unit: str,
                 shares: list[ShareRow], recommended_as_of: date, language: str) -> str:
    t = TEXT[_lang(language)]
    label = metric_label(nutrient, language)
    header = [t["life_stage"], t["recommended"].format(unit=unit), t["share"]]
    rows = [[row.life_stage, number(row.recommended), f"{row.share:.1f} %"] for row in shares]
    return "\n".join([
        t["share_title"].format(metric=label, grams=number(grams), food=food.name), "",
        t["share_line"].format(grams=number(grams), food=food.name, amount=number(amount), unit=unit,
                               metric=_inline(label)),
        "", *_table(header, rows), "",
        sources_line(_files([food]) + [("recommended_amounts", recommended_as_of)], language), "",
        f"_{t['warning']}_",
    ])


def render_recommended(nutrient: str, unit: str, stages: list[tuple[str, float]],
                       as_of: date, language: str) -> str:
    """The recommended daily amount of each life stage, for a question that names no food."""
    t = TEXT[_lang(language)]
    header = [t["life_stage"], t["recommended"].format(unit=unit)]
    return "\n".join([
        t["recommended_title"].format(metric=_inline(metric_label(nutrient, language))), "",
        *_table(header, [[stage, number(amount)] for stage, amount in stages]), "",
        sources_line([("recommended_amounts", as_of)], language), "",
        f"_{t['warning']}_",
    ])
