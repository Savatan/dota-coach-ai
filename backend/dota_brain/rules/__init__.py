from .combat import critical_cast, numbers, reaction, repeated
from .opportunities import ability, defense, retreat, wasted

RULES = {
    "unused_defense": (defense, "Защитный предмет"),
    "unused_ability": (ability, "Способность для выживания"),
    "rapid_loss": (reaction, "Реакция на потерю здоровья"),
    "outnumbered": (numbers, "Численный перевес"),
    "critical_cast": (critical_cast, "Бой при низком здоровье"),
    "retreat": (retreat, "Возможность отхода"),
    "wasted_item": (wasted, "Эффект предмета"),
    "repeated_risk": (repeated, "Повторение ситуации"),
}
