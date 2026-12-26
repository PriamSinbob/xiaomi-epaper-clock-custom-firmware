"""What is on the glass? The lines of the five display types that the firmware can drive, as github.com/hsw/LYWSD02-open has documented
them (docs/eink-segment-map.md, MIT licence), and back from black lines to digits, letters and symbols."""
WF = dict(cells=[(112,99,88,106,125,126,114),(109,97,77,83,84,98,82),(110,95,74,43,78,96,80),(111,93,63,44,73,94,81),(57,54,47,45,46,53,51),
                 (120,118,119,6,123,122,121),(108,104,105,7,117,115,116),(89,90,101,8,103,102,100),(70,66,65,68,75,76,72),(52,49,48,55,58,59,50),
                 (37,36,11,10,9,38,25),(34,33,14,13,12,35,22),(28,26,18,17,16,32,23)],
          flags=dict(left_one=(5,124), temp_one=(39,40), colon1=(91,), colon2=(79,), colon3=(42,), small_dot=(56,), point=(15,), battery=(113,), battery_fill=(107,), ble=(92,),
                     tds=(85,), pm25=(87,), small_percent=(61,), percent=(41,), left_percent=(86,), F=(29,), C=(19,),
                     mouth=(20,), brackets=(21,), nose=(24,), eyes_flat=(27,), eyes_a=(30,), eyes_b=(31,)))
LN = dict(cells=[(113,111,110,85,86,114,112),(107,105,104,84,108,109,106),(100,98,97,48,102,101,99),(94,92,88,47,96,95,93),(69,68,65,64,66,70,67),
                 (78,76,0,82,81,79,77),(74,63,3,2,1,75,73),(61,59,6,5,4,62,60),(55,53,11,10,9,56,54),(51,49,14,13,12,52,50),
                 (45,43,19,18,17,46,44),(41,39,22,21,20,42,40),(37,35,26,25,24,38,36)],
          flags=dict(left_one=(80,), temp_one=(16,), colon1=(103,), colon2=(103,), colon3=(83,), small_dot=(71,), point=(23,), battery=(91,), battery_fill=(90,), ble=(89,),
                     tds=(57,), pm25=(7,), small_percent=(72,), percent=(15,), left_percent=(58,), F=(34,), C=(27,),
                     brackets=(28,), mouth=(29,), nose=(30,), eyes_flat=(31,), eyes_a=(32,), eyes_b=(33,)))
A1 = dict(cells=[(48,51,52,50,47,46,49),(55,58,59,57,54,53,56),(65,68,69,67,64,63,66),(72,75,76,74,71,70,73),(79,82,83,81,78,77,80),
                 (92,95,96,94,91,90,93),(99,102,103,101,98,97,100),(106,109,110,108,105,104,107),(2,5,6,4,1,0,3),(9,12,13,11,8,7,10),
                 (18,21,22,20,17,16,19),(25,28,29,27,24,23,26),(33,36,37,35,32,31,34)],
          flags=dict(left_one=(89,), temp_one=(15,), colon1=(60,), colon2=(61,), colon3=(62,), small_dot=(85,), point=(30,), battery=(86,), battery_fill=(87,), ble=(88,),
                     tds=(113,), pm25=(112,), small_percent=(84,), percent=(14,), left_percent=(111,), F=(39,), C=(38,),
                     brackets=(40,), mouth=(41,), nose=(42,), eyes_flat=(43,), eyes_a=(44,), eyes_b=(45,)))
KINDS = {0: ("WF", WF), 1: ("LN", LN), 2: ("W2", WF), 3: ("W3", WF), 6: ("A1", A1)}

SEGMENTS = "abcdefg"
SHAPES = {"": " ", "abcdef": "0", "bc": "1", "abdeg": "2", "abcdg": "3", "bcfg": "4", "acdfg": "5", "acdefg": "6", "abc": "7", "abcdefg": "8", "abcdfg": "9", "g": "-",
          "abcefg": "A", "adefg": "E", "aefg": "F", "bcdef": "U", "abcef": "^", "cefg": "h", "c": "i", "ceg": "n", "cdeg": "o", "eg": "r", "defg": "t", "def": "L"}      # ^: half an M


def read(kind, black):
    """Black lines -> ({field: text}, {symbols}). Every black line has to belong to something"""
    _, m = KINDS[kind]; black, known = set(black), set()
    cells = []
    for lines in m["cells"]:
        on = "".join(s for s, l in zip(SEGMENTS, lines) if l in black); known |= set(lines)
        cells.append(SHAPES.get(on, f"<{on}>"))
    flags = set()
    for name, lines in m["flags"].items():
        known |= set(lines); n = sum(l in black for l in lines)
        assert n in (0, len(lines)), f"half a symbol: {name}"
        if n: flags.add(name)
    assert not black - known, f"lines without a segment: {black - known}"
    one = lambda name: "1" if name in flags else " "
    return dict(time="".join(cells[:2]) + ":" + "".join(cells[2:4]), small=cells[4], left=one("left_one") + "".join(cells[5:8]), middle="".join(cells[8:10]),
                temp=one("temp_one") + "".join(cells[10:12]) + ("." if "point" in flags else " ") + cells[12]), flags - {"left_one", "temp_one", "point"}
