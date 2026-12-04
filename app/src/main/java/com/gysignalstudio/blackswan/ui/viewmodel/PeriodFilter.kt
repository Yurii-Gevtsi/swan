package com.gysignalstudio.blackswan.ui.viewmodel

import java.util.Calendar
import java.util.Locale

/** A calendar day without a time zone: event dates are plain YYYY-MM-DD strings. */
data class Day(val year: Int, val month: Int, val day: Int) : Comparable<Day> {
    val iso: String get() = String.format(Locale.ROOT, "%04d-%02d-%02d", year, month, day)

    /** Days since 1970-01-01 (proleptic Gregorian calendar). */
    val epochDay: Long
        get() {
            val y = if (month <= 2) year - 1 else year
            val era = Math.floorDiv(y, 400)
            val yearOfEra = y - era * 400
            val dayOfYear = (153 * (month + (if (month > 2) -3 else 9)) + 2) / 5 + day - 1
            val dayOfEra = yearOfEra * 365 + yearOfEra / 4 - yearOfEra / 100 + dayOfYear
            return era * 146097L + dayOfEra - 719468L
        }

    /** 1 = Monday … 7 = Sunday. */
    val dayOfWeek: Int get() = (Math.floorMod(epochDay + 3, 7L) + 1).toInt()

    fun plusDays(days: Long): Day = ofEpochDay(epochDay + days)

    fun minusMonths(months: Int): Day {
        val index = year * 12 + (month - 1) - months
        val newYear = Math.floorDiv(index, 12)
        val newMonth = Math.floorMod(index, 12) + 1
        return Day(newYear, newMonth, minOf(day, lengthOfMonth(newYear, newMonth)))
    }

    override fun compareTo(other: Day): Int = epochDay.compareTo(other.epochDay)

    companion object {
        fun ofEpochDay(epochDay: Long): Day {
            val z = epochDay + 719468L
            val era = Math.floorDiv(z, 146097L)
            val dayOfEra = z - era * 146097L
            val yearOfEra = (dayOfEra - dayOfEra / 1460 + dayOfEra / 36524 - dayOfEra / 146096) / 365
            val dayOfYear = dayOfEra - (365 * yearOfEra + yearOfEra / 4 - yearOfEra / 100)
            val mp = (5 * dayOfYear + 2) / 153
            val d = (dayOfYear - (153 * mp + 2) / 5 + 1).toInt()
            val m = (if (mp < 10) mp + 3 else mp - 9).toInt()
            val y = (yearOfEra + era * 400 + if (m <= 2) 1 else 0).toInt()
            return Day(y, m, d)
        }

        fun lengthOfMonth(year: Int, month: Int): Int = when (month) {
            2 -> if (year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)) 29 else 28
            4, 6, 9, 11 -> 30
            else -> 31
        }

        fun today(): Day {
            val now = Calendar.getInstance()
            return Day(now.get(Calendar.YEAR), now.get(Calendar.MONTH) + 1, now.get(Calendar.DAY_OF_MONTH))
        }
    }
}

enum class PeriodKind { ALL, YEAR, MONTH, WEEK, LAST_WEEKS, LAST_MONTHS }

/**
 * The time window the map shows: everything, a year, a month of the current year, a week
 * (Monday to Sunday, cut to the month) of the current month, or the last 1–3 weeks or
 * months up to today. Both ends are inclusive.
 */
data class PeriodFilter(
    val kind: PeriodKind,
    val start: Day?,
    val end: Day?,
    val count: Int = 0
) {
    fun contains(date: String): Boolean =
        (start == null || date >= start.iso) && (end == null || date.take(10) <= end.iso)

    fun overlapsYear(year: Int): Boolean =
        (start == null || start.year <= year) && (end == null || end.year >= year)

    companion object {
        val ALL = PeriodFilter(PeriodKind.ALL, null, null)
        val QUICK_COUNTS = listOf(1, 2, 3)

        fun year(year: Int) = PeriodFilter(PeriodKind.YEAR, Day(year, 1, 1), Day(year, 12, 31))

        fun month(year: Int, month: Int) =
            PeriodFilter(PeriodKind.MONTH, Day(year, month, 1), Day(year, month, Day.lengthOfMonth(year, month)))

        /** The last [weeks] weeks: today and the 7 × weeks − 1 days before it. */
        fun lastWeeks(weeks: Int, today: Day) =
            PeriodFilter(PeriodKind.LAST_WEEKS, today.plusDays(-(7L * weeks - 1)), today, weeks)

        /** The last [months] months: from the day after the same date [months] months ago. */
        fun lastMonths(months: Int, today: Day) =
            PeriodFilter(PeriodKind.LAST_MONTHS, today.minusMonths(months).plusDays(1), today, months)

        /** Months of the current year up to the current one, latest first. */
        fun monthsOfYear(today: Day): List<PeriodFilter> =
            (today.month downTo 1).map { month(today.year, it) }

        /** Weeks of the current month that have begun, latest first. */
        fun weeksOfMonth(today: Day): List<PeriodFilter> {
            val first = Day(today.year, today.month, 1)
            val last = Day(today.year, today.month, Day.lengthOfMonth(today.year, today.month))
            val weeks = mutableListOf<PeriodFilter>()
            var start = first
            while (start <= today) {
                val sunday = start.plusDays((7 - start.dayOfWeek).toLong())
                val end = if (sunday > last) last else sunday
                weeks += PeriodFilter(PeriodKind.WEEK, start, end)
                start = end.plusDays(1)
            }
            return weeks.reversed()
        }

        fun years(today: Day, firstYear: Int): List<PeriodFilter> =
            (today.year downTo firstYear).map { year(it) }
    }
}

private val MONTHS_UK = listOf(
    "Січень", "Лютий", "Березень", "Квітень", "Травень", "Червень",
    "Липень", "Серпень", "Вересень", "Жовтень", "Листопад", "Грудень"
)
private val MONTHS_UK_GENITIVE = listOf(
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"
)
private val MONTHS_EN = listOf(
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
)

fun monthName(month: Int, isUk: Boolean): String = (if (isUk) MONTHS_UK else MONTHS_EN)[month - 1]

fun PeriodFilter.label(isUk: Boolean): String = when (kind) {
    PeriodKind.ALL -> if (isUk) "Усі роки" else "All years"
    PeriodKind.YEAR -> start!!.year.toString()
    PeriodKind.MONTH -> "${monthName(start!!.month, isUk)} ${start.year}"
    PeriodKind.WEEK -> {
        val days = if (start!!.day == end!!.day) "${start.day}" else "${start.day}–${end.day}"
        if (isUk) "$days ${MONTHS_UK_GENITIVE[start.month - 1]}" else "${MONTHS_EN[start.month - 1].take(3)} $days"
    }
    PeriodKind.LAST_WEEKS -> when {
        isUk && count == 1 -> "Останній тиждень"
        isUk -> "Останні $count тижні"
        count == 1 -> "Last week"
        else -> "Last $count weeks"
    }
    PeriodKind.LAST_MONTHS -> when {
        isUk && count == 1 -> "Останній місяць"
        isUk -> "Останні $count місяці"
        count == 1 -> "Last month"
        else -> "Last $count months"
    }
}
