"""Simple Calorie Tracker for Pakistani meals.
Streamlit (UI) + Groq (AI feedback). No database: data lives in the session,
and you can download / restore a JSON backup from the sidebar.
"""
import json
from datetime import datetime, timedelta, timezone

import streamlit as st
from groq import Groq

st.set_page_config(page_title="Calorie Tracker", page_icon="🍛", layout="centered")

# If Groq retires this model, pick a current one from https://console.groq.com/docs/models
MODEL = "llama-3.3-70b-versatile"

MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]

ACTIVITY = {
    "Sedentary (little or no exercise)": 1.2,
    "Lightly active (exercise 1-3 days/week)": 1.375,
    "Moderately active (exercise 3-5 days/week)": 1.55,
    "Very active (exercise 6-7 days/week)": 1.725,
    "Extra active (hard training or physical job)": 1.9,
}

# Calories added or removed per day. 7,700 kcal is roughly 1 kg of body weight.
GOALS = {
    "Maintain weight": 0,
    "Gradual loss (about 0.5 kg/week, -500 kcal/day)": -500,
    "Gradual gain (about 0.25 kg/week, +300 kcal/day)": 300,
}

DEFAULT_PROFILE = {
    "age": 30, "sex": "Male", "height_cm": 170.0, "weight": 70.0,
    "activity": list(ACTIVITY)[0], "goal": list(GOALS)[0],
}

# name: (portion, grams (or ml), kcal, protein g, carbs g, fat g) -- per 1 portion.
# Values are typical averages for home-style cooking; real dishes vary.
FOODS = {
    "Roti (plain)": ("1 medium roti", 40, 110, 3.5, 22, 1),
    "Roti with ghee": ("1 medium roti", 45, 150, 3.6, 22, 5),
    "Paratha (plain)": ("1 medium paratha", 80, 260, 5, 34, 11),
    "Aloo paratha": ("1 medium paratha", 120, 300, 6, 42, 12),
    "Naan": ("1 piece", 90, 260, 8, 45, 5),
    "Puri": ("1 piece", 40, 150, 2.5, 17, 8),
    "Bread slice (white)": ("1 slice", 28, 75, 2.5, 14, 1),
    "Rusk": ("1 piece", 10, 40, 1, 7, 1),
    "Chawal (boiled rice)": ("1 cup", 160, 205, 4.3, 45, 0.4),
    "Chicken biryani": ("1 plate", 350, 540, 24, 65, 20),
    "Pulao": ("1 plate", 250, 395, 15, 52, 14),
    "Daal chana": ("1 katori", 150, 190, 10, 24, 6),
    "Daal masoor": ("1 katori", 150, 160, 9, 20, 5),
    "Daal mash": ("1 katori", 150, 200, 10, 22, 8),
    "Daal moong": ("1 katori", 150, 150, 9, 19, 4),
    "Chana masala": ("1 katori", 150, 210, 9, 27, 7),
    "Rajma": ("1 katori", 150, 185, 9, 26, 5),
    "Aloo gobi": ("1 katori", 150, 140, 3, 16, 7),
    "Aloo sabzi": ("1 katori", 150, 170, 3, 24, 7),
    "Bhindi": ("1 katori", 150, 130, 3, 11, 8),
    "Palak paneer": ("1 katori", 150, 230, 10, 8, 18),
    "Mixed sabzi": ("1 katori", 150, 115, 3, 12, 6),
    "Chicken karahi": ("1 serving", 200, 330, 28, 6, 22),
    "Chicken curry (salan)": ("1 serving", 200, 300, 24, 8, 19),
    "Mutton karahi": ("1 serving", 200, 400, 26, 5, 31),
    "Beef nihari": ("1 bowl", 250, 450, 28, 8, 34),
    "Haleem": ("1 bowl", 250, 345, 22, 30, 15),
    "Fish curry": ("1 serving", 200, 280, 25, 6, 17),
    "Fish fry": ("1 piece", 120, 220, 22, 5, 12),
    "Seekh kabab": ("1 piece", 50, 110, 8, 2, 8),
    "Chapli kabab": ("1 piece", 90, 220, 12, 8, 16),
    "Shami kabab": ("1 piece", 50, 100, 6, 6, 6),
    "Chicken tikka": ("1 piece", 100, 165, 25, 2, 6),
    "Chicken shawarma": ("1 roll", 250, 440, 25, 40, 20),
    "Samosa (aloo)": ("1 piece", 80, 220, 4, 24, 12),
    "Pakora": ("4 pieces", 60, 170, 4, 14, 11),
    "Chana chaat": ("1 plate", 150, 200, 8, 30, 5),
    "Egg (boiled)": ("1 large egg", 50, 75, 6.3, 0.6, 5.3),
    "Egg (fried)": ("1 egg", 46, 90, 6, 0.4, 7),
    "Omelette": ("1 egg omelette", 60, 115, 7, 1, 9),
    "Chai (milk + sugar)": ("1 cup", 200, 90, 3, 12, 3),
    "Milk (whole)": ("1 glass", 250, 160, 8, 12, 9),
    "Dahi (yogurt)": ("1 katori", 150, 95, 5, 7, 5),
    "Lassi (sweet)": ("1 glass", 250, 200, 6, 30, 6),
    "Raita": ("1 katori", 100, 60, 3, 5, 3),
    "Suji halwa": ("1 small bowl", 100, 290, 3, 40, 13),
    "Kheer": ("1 bowl", 150, 250, 6, 38, 8),
    "Gulab jamun": ("1 piece", 40, 150, 2, 22, 6),
    "Jalebi": ("1 piece", 30, 110, 0.5, 20, 3),
    "Banana": ("1 medium", 118, 105, 1.3, 27, 0.4),
    "Apple": ("1 medium", 180, 95, 0.5, 25, 0.3),
    "Mango": ("1 medium", 200, 120, 1.6, 30, 0.8),
    "Almonds": ("10 pieces", 12, 70, 2.5, 2.5, 6),
    "Peanuts (mungphali)": ("1 handful", 30, 170, 7.5, 5, 14),
    "Cooking oil / ghee": ("1 teaspoon", 5, 45, 0, 0, 5),
    "Sugar": ("1 teaspoon", 4, 16, 0, 4, 0),
    "Soft drink": ("1 glass", 250, 105, 0, 27, 0),
}


# ---------- helpers ----------
def today_pk():
    """Today's date in Pakistan time (UTC+5), since the server runs in UTC."""
    return (datetime.now(timezone.utc) + timedelta(hours=5)).date()


def init_state():
    st.session_state.setdefault("profile", None)
    st.session_state.setdefault("custom_foods", {})
    st.session_state.setdefault("log", [])
    st.session_state.setdefault("next_id", 1)


def all_foods():
    return {**FOODS, **st.session_state.custom_foods}


def calc_target(p):
    """Mifflin-St Jeor BMR -> x activity factor -> +/- goal adjustment."""
    sex_term = 5 if p["sex"] == "Male" else -161
    bmr = 10 * p["weight"] + 6.25 * p["height_cm"] - 5 * p["age"] + sex_term
    factor = ACTIVITY[p["activity"]]
    tdee = bmr * factor
    adjust = GOALS[p["goal"]]
    floor = 1500 if p["sex"] == "Male" else 1200  # common safe minimums
    return {
        "sex_term": sex_term, "bmr": bmr, "factor": factor, "tdee": tdee,
        "adjust": adjust, "raw": tdee + adjust, "floor": floor,
        "target": max(tdee + adjust, floor),
    }


def totals(entries):
    return {k: sum(e[k] * e["servings"] for e in entries)
            for k in ("kcal", "protein", "carbs", "fat")}


# ---------- tabs ----------
def profile_tab():
    prof = st.session_state.profile or DEFAULT_PROFILE
    unit = st.radio("Height unit", ["cm", "ft / in"], horizontal=True)

    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        age = c1.number_input("Age (years)", 18, 100, int(prof["age"]))
        sex = c2.selectbox("Sex", ["Male", "Female"],
                           index=["Male", "Female"].index(prof["sex"]))

        if unit == "cm":
            height_cm = st.number_input("Height (cm)", 120.0, 230.0,
                                        float(prof["height_cm"]), step=0.5)
        else:
            total_in = prof["height_cm"] / 2.54
            ft0 = int(total_in // 12)
            in0 = min(round(total_in - ft0 * 12, 1), 11.5)
            f1, f2 = st.columns(2)
            feet = f1.number_input("Feet", 3, 7, ft0)
            inches = f2.number_input("Inches", 0.0, 11.5, float(in0), step=0.5)
            height_cm = (feet * 12 + inches) * 2.54

        weight = st.number_input("Weight (kg)", 30.0, 250.0,
                                 float(prof["weight"]), step=0.5)
        activity = st.selectbox("Activity level", list(ACTIVITY),
                                index=list(ACTIVITY).index(prof["activity"]))
        goal = st.selectbox("Goal", list(GOALS),
                            index=list(GOALS).index(prof["goal"]))

        if st.form_submit_button("Save profile", type="primary"):
            st.session_state.profile = {
                "age": age, "sex": sex, "height_cm": round(height_cm, 1),
                "weight": weight, "activity": activity, "goal": goal,
            }
            st.rerun()

    p = st.session_state.profile
    if not p:
        st.info("Fill in your details and press **Save profile** to see your daily target.")
        return

    r = calc_target(p)
    sign = "+ 5" if r["sex_term"] == 5 else "- 161"
    st.subheader("Your daily calorie target")
    st.markdown(
        f"**Step 1: BMR (Mifflin-St Jeor)** - calories your body burns at rest  \n"
        f"`BMR = 10 x weight + 6.25 x height - 5 x age {sign}`  \n"
        f"`BMR = 10 x {p['weight']:g} + 6.25 x {p['height_cm']:g} - 5 x {p['age']} {sign}"
        f" = {r['bmr']:.0f} kcal`\n\n"
        f"**Step 2: Maintenance calories** - BMR x activity factor  \n"
        f"`{r['bmr']:.0f} x {r['factor']} = {r['tdee']:.0f} kcal`\n\n"
        f"**Step 3: Goal adjustment** ({p['goal']})  \n"
        f"`{r['tdee']:.0f} {r['adjust']:+d} = {r['raw']:.0f} kcal`"
    )
    if r["raw"] < r["floor"]:
        st.warning(f"That is below the common safe minimum of {r['floor']} kcal/day, "
                   f"so the target is raised to {r['floor']}.")
    st.success(f"**Daily target: {r['target']:.0f} kcal**")
    st.caption("This is an estimate for healthy adults, not medical advice. "
               "Check with a doctor or dietitian if you have a health condition.")


def log_tab(day, target):
    foods = all_foods()
    c1, c2, c3 = st.columns([3, 1.3, 2])
    name = c1.selectbox("Food", sorted(foods))
    servings = c2.number_input("Servings", 0.25, 20.0, 1.0, step=0.25)
    meal = c3.selectbox("Meal", MEALS)

    portion, grams, kcal, p, c, f = foods[name]
    st.caption(f"1 serving = {portion} (~{grams} g): {kcal} kcal | "
               f"protein {p} g | carbs {c} g | fat {f} g")

    if st.button("Add to log", type="primary"):
        st.session_state.log.append({
            "id": st.session_state.next_id, "date": day.isoformat(), "meal": meal,
            "food": name, "portion": portion, "servings": servings,
            "kcal": kcal, "protein": p, "carbs": c, "fat": f,
        })
        st.session_state.next_id += 1
        st.rerun()

    entries = [e for e in st.session_state.log if e["date"] == day.isoformat()]
    t = totals(entries)

    st.divider()
    m1, m2, m3 = st.columns(3)
    m1.metric("Eaten", f"{t['kcal']:.0f} kcal")
    if target:
        m2.metric("Target", f"{target:.0f} kcal")
        m3.metric("Remaining", f"{target - t['kcal']:.0f} kcal")
        st.progress(min(t["kcal"] / target, 1.0))
    else:
        st.info("Save your profile to see your target and remaining calories.")
    st.caption(f"Protein {t['protein']:.0f} g | Carbs {t['carbs']:.0f} g | Fat {t['fat']:.0f} g")

    if not entries:
        st.write("Nothing logged for this day yet.")
    for m in MEALS:
        items = [e for e in entries if e["meal"] == m]
        if not items:
            continue
        st.markdown(f"#### {m} - {totals(items)['kcal']:.0f} kcal")
        for e in items:
            label = (f"{e['food']} x {e['servings']:g} ({e['portion']}) - "
                     f"{e['kcal'] * e['servings']:.0f} kcal")
            with st.expander(label):
                new_s = st.number_input("Servings", 0.25, 20.0, float(e["servings"]),
                                        step=0.25, key=f"s{e['id']}")
                new_m = st.selectbox("Meal", MEALS, index=MEALS.index(e["meal"]),
                                     key=f"m{e['id']}")
                b1, b2 = st.columns(2)
                if b1.button("Save changes", key=f"save{e['id']}"):
                    e["servings"], e["meal"] = new_s, new_m
                    st.rerun()
                if b2.button("Delete", key=f"del{e['id']}"):
                    st.session_state.log = [x for x in st.session_state.log
                                            if x["id"] != e["id"]]
                    st.rerun()


def custom_tab():
    st.write("Add your own foods. Values are for **one portion**.")
    with st.form("custom_form", clear_on_submit=True):
        name = st.text_input("Food name")
        portion = st.text_input("Portion description (e.g. 1 katori, 1 piece)")
        grams = st.number_input("Grams per portion", 1.0, 2000.0, 100.0)
        k1, k2, k3, k4 = st.columns(4)
        kcal = k1.number_input("Calories", 0.0, 3000.0, 0.0,
                               help="Enter 0 to calculate from macros: 4 x protein + 4 x carbs + 9 x fat")
        protein = k2.number_input("Protein (g)", 0.0, 300.0, 0.0)
        carbs = k3.number_input("Carbs (g)", 0.0, 500.0, 0.0)
        fat = k4.number_input("Fat (g)", 0.0, 300.0, 0.0)

        if st.form_submit_button("Add food", type="primary"):
            name = name.strip()
            if not name or not portion.strip():
                st.error("Please enter a name and a portion description.")
            elif name in all_foods():
                st.error("A food with this name already exists.")
            else:
                if kcal == 0:
                    kcal = 4 * protein + 4 * carbs + 9 * fat
                st.session_state.custom_foods[name] = [
                    portion.strip(), grams, round(kcal), protein, carbs, fat]
                st.success(f"Added {name}.")

    if st.session_state.custom_foods:
        st.markdown("#### Your custom foods")
        for name, v in list(st.session_state.custom_foods.items()):
            c1, c2 = st.columns([5, 1])
            c1.write(f"**{name}** - {v[0]} ({v[1]:g} g): {v[2]} kcal | "
                     f"P {v[3]:g} | C {v[4]:g} | F {v[5]:g}")
            if c2.button("Delete", key=f"cf_{name}"):
                del st.session_state.custom_foods[name]
                st.rerun()


def ai_tab(day, target):
    st.write("Get short, practical feedback on your day from an AI model (Groq).")
    entries = [e for e in st.session_state.log if e["date"] == day.isoformat()]
    if not entries:
        st.info("Log some food for this day first.")
        return
    if st.button("Generate feedback", type="primary"):
        t = totals(entries)
        lines = "\n".join(
            f"- {e['meal']}: {e['food']} x {e['servings']:g} ({e['portion']}), "
            f"{e['kcal'] * e['servings']:.0f} kcal" for e in entries)
        goal = st.session_state.profile["goal"] if st.session_state.profile else "not set"
        prompt = (
            f"Daily target: {target:.0f} kcal. Goal: {goal}.\n"
            f"Food eaten today:\n{lines}\n"
            f"Totals: {t['kcal']:.0f} kcal, protein {t['protein']:.0f} g, "
            f"carbs {t['carbs']:.0f} g, fat {t['fat']:.0f} g.\n\n"
            "Give: (1) a 2-sentence assessment of the day, (2) three practical "
            "suggestions using common Pakistani foods and household portions, "
            "(3) one short reminder that this is general guidance, not medical advice."
        ) if target else None
        if prompt is None:
            st.warning("Save your profile first so the AI knows your target.")
            return
        try:
            client = Groq(api_key=st.secrets["GROQ_API_KEY"])
            with st.spinner("Thinking..."):
                reply = client.chat.completions.create(
                    model=MODEL, temperature=0.4,
                    messages=[
                        {"role": "system", "content":
                         "You are a friendly nutrition assistant for adults in Pakistan. "
                         "Use only the numbers given. Do not recalculate them. "
                         "Keep the answer under 200 words."},
                        {"role": "user", "content": prompt},
                    ],
                )
            st.markdown(reply.choices[0].message.content)
        except KeyError:
            st.error("GROQ_API_KEY is missing. Add it in the app's Secrets settings.")
        except Exception as ex:  # network error, invalid key, retired model...
            st.error(f"Could not get a response from Groq: {ex}")


def sidebar_backup():
    st.sidebar.header("Backup")
    st.sidebar.caption("Data is kept only while the app session is open. "
                       "Download a backup to keep it.")
    data = {k: st.session_state[k] for k in ("profile", "custom_foods", "log", "next_id")}
    st.sidebar.download_button("Download backup", json.dumps(data, indent=2),
                               file_name="calorie_backup.json", mime="application/json")
    up = st.sidebar.file_uploader("Restore backup", type="json")
    if up and st.sidebar.button("Restore"):
        try:
            data = json.load(up)
            for k in ("profile", "custom_foods", "log", "next_id"):
                st.session_state[k] = data[k]
            st.rerun()
        except (ValueError, KeyError):
            st.sidebar.error("That file is not a valid backup.")


# ---------- main ----------
init_state()
st.title("🍛 Calorie Tracker")
sidebar_backup()

day = st.date_input("Date", value=today_pk())
profile = st.session_state.profile
target = calc_target(profile)["target"] if profile else None

tab1, tab2, tab3, tab4 = st.tabs(["Profile & Target", "Food Log", "Custom Foods", "AI Feedback"])
with tab1:
    profile_tab()
with tab2:
    log_tab(day, target)
with tab3:
    custom_tab()
with tab4:
    ai_tab(day, target)
