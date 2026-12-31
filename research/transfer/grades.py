"""Frozen assessment contract. No count is inferred from a label match alone."""
from .reader import space

# code -> kind, blocked question, missing distinction, retest
REASONS = {
    "aggregation": ("source", "components", "Состав или способ агрегации неоднозначен",
                    "Раздельные ряды и правило совместности, весов или выбора"),
    "component_criteria": ("knowledge", "episode", "Условия наступления компонент не заданы до конца",
                           "Уточнить роли и границы эпизода, проверить по двум наблюдениям"),
    "atomic": ("code", "guard", "Есть отдельный признак без операционального критерия",
               "Сформулировать проверяемое сравнение и проверить обе стороны"),
    "controls": ("source", "guard", "Перечень контролей не задаёт условия активации",
                 "Уточнить необходимые и достаточные условия, проверить смену режима"),
    "condition": ("code", "guard", "Условие остаётся текстом", "Выделить аргументы, проверить истину и ложь"),
    "direction": ("source", "direction", "Условное направление не задаёт одну ветвь",
                  "Уточнить режим и проверить оба знака"),
    "slash": ("source", "alternatives", "Неясно, обязательны ли оба компонента",
              "Развести компоненты и проверить эпизод только с первым или вторым признаком"),
    "document": ("knowledge", "confirmation", "Источник не задаёт проверку подлинности и окончательной сферы",
                 "Сопоставить решение, участников, момент публикации и действия"),
    "surprise_definition": ("source", "surprise", "Не определены эталон ожиданий и размер неожиданности",
                            "Задать доступный до события винтаж ожиданий и меру отклонения"),
    "evidence_limit": ("knowledge", "entitlement", "Свободная доля, исполнение или предел доказательства не формализованы целиком",
                       "Сверить документ и границу вывода в check, подтвердить доступ конкретного потребителя"),
    "unconfirmed": ("identity", "confirmed_path", "Нет подтверждённых концов",
                    "Получить независимые основания для адресов и периода, повторить срез"),
    "action": ("code", "episode", "Не выделены участники и действие", "Разметить роли и отличающий эпизод"),
    "critical_level_or_change": ("source", "threshold", "Неясно, критичен уровень или темп падения",
                                 "Сравнить снижение выше порога с низким неизменным уровнем"),
    "forecast_horizon": ("knowledge", "multiple", "Не указан горизонт прогнозной прибыли",
                         "Уточнить период EPS, сопоставить винтаж и валюту"),
    "detector": ("code", "detection", "Нет проверки базы и направленного хвоста",
                 "Проверить границу и предшествующее значение"),
    "projection": ("code", "predicate", "Есть ref без вычислимого условия",
                   "Проверить применение определения при смене входов"),
    "language": ("language", "unproved", "Не установлено", "Предъявить различимые случаи"),
    "conflict": ("conflict", "inconsistency", "Не установлено", "Проверить несовместимые свидетельства"),
}


def category(key, r):
    ns = space(key)
    if ns == "E":
        return r["raw"]["Node_Kind"]
    if ns == "L":
        return r["raw"]["Relation_Class"]
    if ns == "B":
        return r["p"]["status"]
    if ns == "object":
        return r["p"]["role"]
    return ns


def grade(key, r, base=False):
    kind, p = space(key), r["p"]
    if base and kind == "E":
        return "stored", "projection"
    if base and kind == "L":
        return "partial", "condition"
    reason = p.get("loss", "")
    if not reason:
        return "full", ""
    # A broad action tag and lexical split alone do not count as a checked event.
    if kind == "E" and p["rule"] in ("participant/2", "classification/1", "unresolved/1"):
        if not p.get("has_test"):
            return "stored", reason
    return "partial", reason
