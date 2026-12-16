"""Three languages for DressLoop: English (en), Kazakh (kk), Russian (ru).

t("English text") returns the text in the chosen language. The English text is the key; the
translations live in translations.py. A missing translation falls back to English, so nothing breaks.
Column names of tables and charts are translated automatically when they are shown.
"""
import pandas as pd
import streamlit as st

from translations import KK, RU

LANGS = {"kk": "ҚАЗ", "ru": "РУС", "en": "ENG"}
DEFAULT = "en"
_TABLES = {"kk": KK, "ru": RU}


def lang():
    try:
        return st.session_state.get("lang", DEFAULT)
    except Exception:          # outside a Streamlit run (scripts, tests)
        return DEFAULT


import os
_LOG = os.environ.get("DL_I18N_MISSING")      # developer aid: file to collect texts without a translation


def t(text):
    if not isinstance(text, str):
        return text
    table = _TABLES.get(lang())
    if table is None:
        return text
    if _LOG and text not in table and text.strip():
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write(text.replace("\n", "\\n") + "\n")
    return table.get(text, text)


def pick(**variants):
    """Inline choice for longer texts: pick(en='…', kk='…', ru='…')."""
    return variants.get(lang()) or variants.get("en", "")


def switcher(key="lang_switch"):
    """Language buttons ҚАЗ · РУС · ENG; the choice is kept for the whole session."""
    cur = lang()
    choice = st.segmented_control("Language", list(LANGS), default=cur, format_func=lambda k: LANGS[k],
                                  key=key, label_visibility="collapsed")
    if choice and choice != cur:
        st.session_state["lang"] = choice
        st.rerun()


# ---------------------------------------------------------------- translate table and chart headers on display
def _cell(v, table):
    """Translate a table cell when it is a known fixed word (status, colour, category, town...)."""
    if not isinstance(v, str):
        return v
    if v in table:
        return table[v]
    cap = v[:1].upper() + v[1:]
    if v.islower() and cap in table:       # colours are stored lower-case: 'burgundy' -> 'Burgundy'
        return table[cap]
    return v


def _tr_frame(data):
    if lang() == DEFAULT or not isinstance(data, pd.DataFrame):
        return data
    out = data.rename(columns=lambda c: t(c) if isinstance(c, str) else c)
    table = KK if lang() == "kk" else RU
    for col in out.columns:
        if out[col].dtype == object or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(lambda v: _cell(v, table))
    if isinstance(out.index.name, str):
        out.index = out.index.rename(t(out.index.name))
    return out


def _wrap(fn):
    def inner(data=None, *args, **kwargs):
        return fn(_tr_frame(data), *args, **kwargs)
    inner._dl_wrapped = True
    return inner


def install():
    """Translate DataFrame headers in st.dataframe / st.bar_chart / st.line_chart (once per process)."""
    for name in ("dataframe", "bar_chart", "line_chart"):
        fn = getattr(st, name)
        if not getattr(fn, "_dl_wrapped", False):
            setattr(st, name, _wrap(fn))
