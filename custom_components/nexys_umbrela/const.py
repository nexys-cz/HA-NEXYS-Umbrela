"""Společné konstanty."""

DOMAIN = "nexys_umbrela"
VERSION = "0.12.0"
REPOSITORY = "nexys-cz/NEXYS-Umbrela-HA"
OLD_REPOSITORY = "nexys-cz/HA-NEXYS-Umbrela"  # název do verze 0.10.1, obchod ho může mít ještě uložený
CONF_MAC = "mac"
CONF_AREA = "area"
CONF_LINKS = "links"    # číslo kusu ve výkresu -> entita, u žaluzií s písmenem c
CONF_SHOW = "show"      # číslo kusu ve výkresu -> co u něj ukázat
CONF_WEATHER = "weather"  # předpověď pro výhled z oken, společná pro celou Umbrelu
CONF_ROOM = "room"      # co ukázat nad mapou

# Hodnoty místnosti v pořadí, v jakém se ukazují
ROOM_VALUES = ("temperature", "humidity", "illuminance", "carbon_dioxide")
ROOM_CLIMATE = "climate"
ROOM_OTHER = "other"

SUN = "sun.sun"         # slunce je v Home Assistantu jen jedno

# Umbrela se pozná podle typu zařízení, začátek názvu je záloha.
PROJECT = "nexys.umbrela"
NAME_PREFIX = "nexys-umbrela"

RELEASE_HOURS = 1       # jak často se ptát GitHubu na novou verzi integrace
SCAN_HOURS = 6          # jak často hledat nové radary, které se samy neohlásily
PLAN_SECONDS = 300      # jak často číst výkres místnosti pro jistotu, změnu radar ohlásí hned
ROOMS_SECONDS = 60      # jak často se podívat na seznam místností
ROOMS_VIEWED = 10       # totéž, když je otevřená mapa místnosti bez radaru
PEOPLE_SECONDS = 0.3    # polohy osob, jen když se někdo dívá na mapu
PAGE_SECONDS = 40        # stažení stránky s mapou
SILENCE_SECONDS = 45    # po takové době ticha je radar nedostupný
LOST_SECONDS = 180      # potom ho začít hledat na jiné IP adrese
