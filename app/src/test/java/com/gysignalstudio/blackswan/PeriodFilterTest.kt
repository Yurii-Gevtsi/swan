package com.gysignalstudio.blackswan

import com.gysignalstudio.blackswan.ui.viewmodel.Day
import com.gysignalstudio.blackswan.ui.viewmodel.PeriodFilter
import com.gysignalstudio.blackswan.ui.viewmodel.PeriodKind
import com.gysignalstudio.blackswan.ui.viewmodel.label
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PeriodFilterTest {
    private val today = Day(2026, 12, 4) // a Friday

    @Test
    fun calendarArithmeticMatchesTheGregorianCalendar() {
        assertEquals(0L, Day(1970, 1, 1).epochDay)
        assertEquals(Day(2026, 12, 4), Day.ofEpochDay(Day(2026, 12, 4).epochDay))
        assertEquals(2, Day(2026, 12, 1).dayOfWeek) // Tuesday
        assertEquals(5, today.dayOfWeek)
        assertEquals(Day(2024, 2, 29), Day(2024, 3, 31).minusMonths(1))
        assertEquals(Day(2025, 12, 31), Day(2026, 1, 1).plusDays(-1))
    }

    @Test
    fun lastWeeksAndMonthsEndToday() {
        val week = PeriodFilter.lastWeeks(1, today)
        assertEquals("2026-11-28", week.start!!.iso)
        assertTrue(week.contains("2026-12-04"))
        assertFalse(week.contains("2026-11-27"))
        assertEquals("2026-11-14", PeriodFilter.lastWeeks(3, today).start!!.iso)
        assertEquals("2026-11-05", PeriodFilter.lastMonths(1, today).start!!.iso)
        assertEquals("2026-09-05", PeriodFilter.lastMonths(3, today).start!!.iso)
    }

    @Test
    fun weeksOfTheCurrentMonthRunMondayToSundayWithinTheMonth() {
        assertEquals(listOf("2026-12-01" to "2026-12-06"),
            PeriodFilter.weeksOfMonth(today).map { it.start!!.iso to it.end!!.iso })
        val late = PeriodFilter.weeksOfMonth(Day(2026, 12, 29))
        assertEquals(listOf("2026-12-28", "2026-12-21", "2026-12-14", "2026-12-07", "2026-12-01"),
            late.map { it.start!!.iso })
        assertEquals("2026-12-31", late.first().end!!.iso)
    }

    @Test
    fun monthsOfTheCurrentYearAndYears() {
        val months = PeriodFilter.monthsOfYear(today)
        assertEquals(12, months.size)
        assertEquals("2026-11-30", months[1].end!!.iso)
        assertTrue(months[1].contains("2026-11-30"))
        assertFalse(months[1].contains("2026-12-01"))
        assertEquals(listOf(2026, 2025, 2024, 2023, 2022), PeriodFilter.years(today, 2022).map { it.start!!.year })
        assertTrue(PeriodFilter.ALL.contains("2022-02-24"))
        assertTrue(PeriodFilter.lastMonths(3, today).overlapsYear(2026))
        assertFalse(PeriodFilter.year(2025).overlapsYear(2026))
    }

    @Test
    fun labelsNameThePeriod() {
        assertEquals("Останні 2 тижні", PeriodFilter.lastWeeks(2, today).label(true))
        assertEquals("Last month", PeriodFilter.lastMonths(1, today).label(false))
        assertEquals("Листопад 2026", PeriodFilter.month(2026, 11).label(true))
        assertEquals("1–6 грудня", PeriodFilter.weeksOfMonth(today).single().label(true))
        assertEquals("Dec 1–6", PeriodFilter.weeksOfMonth(today).single().label(false))
        assertEquals(PeriodKind.YEAR, PeriodFilter.year(2025).kind)
        assertEquals("2025", PeriodFilter.year(2025).label(true))
    }
}
