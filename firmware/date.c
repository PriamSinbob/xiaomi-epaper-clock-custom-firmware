/* LYWSD02 calendar: date and weekday in place of the humidity.
 *
 * An addition to Xiaomi's firmware 1.1.2_0097 (build of April 2021, CRC-32 0aa68ec9) for the LYWSD02 / LYWSD02MMC with the
 * Dialog DA14585. build.py puts this code where five error messages of the debug output were and leads two places of the
 * original here. It only calculates and writes to memory: no hardware access, no waiting, no loops without an end.
 */
#include <stdint.h>

/* What the original keeps in memory */
struct tm8   { uint8_t year, month, day, wday, hour, min, sec, pad; uint32_t now; };        /* month 1-12, wday 0 = Sunday */
struct clock { uint8_t sync_armed, timer, valid, pad; struct tm8 t; };
#define CLOCK        ((const volatile struct clock *)0x07FD4654)
#define ZONE         (*(const volatile int16_t *)0x07FD4688)                  /* minutes; the display shows clock + zone */
#define unpack_time  ((void (*)(uint32_t, struct tm8 *))(0x07FC9026 | 1))     /* seconds since 1970 -> date and time */
#define overlay      ((void (*)(void))(0x07FCAAAE | 1))                       /* the picture for the countdown of the Xiaomi app */
#define FONT_LN      ((volatile uint8_t *)0x07FD0209)                         /* 18 glyphs each, one bit per segment */
#define FONT_WF      ((volatile uint8_t *)0x07FD0384)                         /* also W2 and W3 */
#define FONT_A1      ((volatile uint8_t *)0x07FD03F1)                         /* other order of the segments */

/* The picture before it is drawn: digits 0-9, 10 = nothing; symbols: 1 = on */
enum { SMALL_DIGIT = 4, LEFT_ONE = 5, LEFT = 6, MIDDLE = 9, BLANK = 10 };

/* The installation page may change this byte */
enum { DAY_AND_DATE, FULL_DATE, DAY_MONTH };
__attribute__((section(".layout"), used)) const volatile uint8_t layout = DAY_AND_DATE;

/* Letters. The font of the original has no room for more glyphs, but C, F and t are only used by the countdown. They become
 * the letters of the weekday, and on_overlay() puts them back. */
enum { a = 0x80, b = 0x40, c = 0x20, d = 0x10, e = 0x08, f = 0x04, g = 0x02 };
#define A1(x) (((x) & f ? 1 : 0) | ((x) & e ? 2 : 0) | ((x) & a ? 4 : 0) | ((x) & g ? 8 : 0) | ((x) & d ? 16 : 0) | ((x) & b ? 32 : 0) | ((x) & c ? 64 : 0))
#define WORD(x, y, z) { { x, y, z }, { A1(x), A1(y), A1(z) } }
#define A_ (a|b|c|e|f|g)
#define E_ (a|d|e|f|g)
#define F_ (a|e|f|g)
#define H_ (b|c|e|f|g)
#define S_ (a|c|d|f|g)
#define U_ (b|c|d|e|f)
#define N_ (a|b|c|e|f)          /* an arch: two of them make an M */
#define h_ (c|e|f|g)
#define i_ (c)
#define n_ (c|e|g)
#define o_ (c|d|e|g)
#define r_ (e|g)
#define t_ (d|e|f|g)
#define u_ (c|d|e)
static const uint8_t glyph[3] = { 14, 15, 17 };
static const uint8_t words[][2][3] = {
	WORD(S_, U_, n_), WORD(N_, N_, o_), WORD(t_, U_, E_), WORD(U_, U_, E_), WORD(t_, h_, U_), WORD(F_, r_, i_), WORD(S_, A_, t_),
	WORD(S_, U_, 0),  WORD(N_, o_, 0),  WORD(t_, U_, 0),  WORD(U_, E_, 0),  WORD(t_, h_, 0),  WORD(F_, r_, 0),  WORD(S_, A_, 0),
	{ { 0x9C, 0x8E, 0x1E }, { 0x17, 0x0F, 0x6B } },         /* C, F, t as they were (on A1 the last one is an H) */
};
enum { THREE_LETTERS = 0, TWO_LETTERS = 7, ORIGINAL = 14 };

static void set_glyphs(uint32_t word)
{
	for (uint32_t i = 0; i < 3; i++) {
		uint32_t n = glyph[i];

		FONT_LN[n] = FONT_WF[n] = words[word][0][i];
		FONT_A1[n] = words[word][1][i];
	}
}

/* In place of the humidity, each time when the clock face is put together. picture: all digits and symbols are off. */
void show_date(volatile uint8_t *picture)
{
	struct tm8 t;
	uint32_t tens = 0, units, how = layout;

	if (!CLOCK->valid)              /* nobody has set the time yet */
		return;
	unpack_time(CLOCK->t.now + ZONE * 60, &t);
	for (units = t.day; units >= 10; units -= 10)
		tens++;
	if (!tens)
		tens = BLANK;

	if (how == DAY_AND_DATE) {      /* SAt   26 */
		set_glyphs(THREE_LETTERS + t.wday);
		for (uint32_t i = 0; i < 3; i++)
			picture[LEFT + i] = glyph[i];
		picture[MIDDLE] = tens;
		picture[MIDDLE + 1] = units;
		return;
	}
	picture[LEFT + 1] = tens;
	picture[LEFT + 2] = units;
	uint32_t ten = t.month >= 10, month = ten ? t.month - 10 : t.month;
	if (how == FULL_DATE) {         /* 1226  SA */
		if (ten)
			picture[LEFT_ONE] = 1;
		picture[LEFT] = month;
		set_glyphs(TWO_LETTERS + t.wday);
		picture[MIDDLE] = glyph[0];
		picture[MIDDLE + 1] = glyph[1];
	} else {                        /*  26   12, and beside the minutes the weekday: 1 = Monday ... 7 = Sunday */
		if (ten)
			picture[MIDDLE] = 1;
		picture[MIDDLE + 1] = month;
		picture[SMALL_DIGIT] = t.wday ? t.wday : 7;
	}
}

/* In place of the call of overlay() */
void on_overlay(void)
{
	set_glyphs(ORIGINAL);
	overlay();
}
