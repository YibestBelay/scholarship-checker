"""The rules must reach the same verdicts we reached by hand on real posts (Nov 2026)."""
import unittest
from datetime import date

from rules import MAYBE, SKIP, WORTH, Profile, classify
from sources import Post

PROFILE = Profile(birth_year=2001, birth_month=7, nationality="Ethiopia")
TODAY = date(2026, 11, 16)  # age 25


def post(title, text="", categories=(), headlines=()):
    return Post(key=title, title=title, url="https://example.org/x", text=text,
                categories=list(categories), headlines=list(headlines))


class SkipsTheObviousNos(unittest.TestCase):
    def assert_skipped(self, item, reason_word):
        verdict = classify(item, PROFILE, TODAY)
        self.assertEqual(verdict.bucket, SKIP, verdict)
        self.assertTrue(any(reason_word in r for r in verdict.skip_reasons), verdict.skip_reasons)

    def test_smart_is_for_certain_citizens_only(self):
        self.assert_skipped(post(
            "SMART Scholarship 2027 in USA (Full Tuition + $30,000–$46,000 Annual Stipend)",
            "Eligibility Criteria: Citizens of the United States, Australia, Canada, New Zealand, or the "
            "United Kingdom. Able to obtain and maintain a security clearance."), "citizens")

    def test_epfl_summer_internship_is_for_students(self):
        self.assert_skipped(post(
            "EPFL Summer Internship 2027 in Switzerland | Paid Research Internship",
            "Must remain enrolled in a Bachelor's or Master's program during the fellowship."), "students")

    def test_lpi_needs_current_undergraduates(self):
        self.assert_skipped(post(
            "LPI Internship 2027 in the United States",
            "The applicant must be enrolled in a bachelor's degree program during the semester before the internship."),
            "current students")

    def test_china_is_outside_target_regions(self):
        self.assert_skipped(post(
            "Tsinghua University Amgen Scholars Program 2027 | Fully Funded",
            headlines=["Tsinghua University Amgen Scholars Program 2027 in China | Fully Funded"]), "outside")

    def test_women_only(self):
        self.assert_skipped(post("Swedish Institute Pioneering Women in STEM Scholarship 2027–2028 (Fully Funded)"), "women")

    def test_other_nationality(self):
        self.assert_skipped(post("Italy Scholarships for Pakistani Students 2027 (Bachelor's & Master's)"), "pakistani")

    def test_paid_conference_category(self):
        self.assert_skipped(post("London Youth Diplomacy Forum 2027 in UK | 40 Fully Funded Seats",
                                 categories=["Paid & Fee-Based Conferences"]), "paid")

    def test_guides_are_not_opportunities(self):
        self.assert_skipped(post("How to Apply for the Swedish Institute Scholarship 2027 | A Step by Step Guide"), "guide")

    def test_country_list_without_ethiopia(self):
        self.assert_skipped(post(
            "Commonwealth Shared Scholarships 2027-28 in the UK | Fully Funded",
            "The candidate must be a citizen of eligible Commonwealth countries: Bangladesh, Belize, Botswana, "
            "Ghana, Kenya, Malawi, Nigeria, Rwanda, Uganda, Zambia."), "Ethiopia")

    def test_age_limit_below_your_age(self):
        self.assert_skipped(post("World in Serbia Scholarship 2027", "Master's applicants must be younger than 25 years old."),
                            "age limit")

    def test_bachelors_study(self):
        self.assert_skipped(post("Fully Funded Bachelor's Scholarships 2027 in Germany"), "bachelor")


class KeepsTheRealChances(unittest.TestCase):
    def test_mcw_fellowship_is_worth_checking(self):
        verdict = classify(post(
            "MCW Young Leaders Fellowship 2027 in USA | Fully Funded | MCW Global Fellowship",
            "Applicants must be between 18–26 years old. The program is open to applicants from all countries. "
            "The program has no fee."), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, WORTH, verdict)
        self.assertIn("no fee mentioned", verdict.good_signs)

    def test_hurford_is_worth_checking(self):
        verdict = classify(post(
            "Hurford Youth Fellowship Program 2027 in the USA (Fully Funded)",
            "The candidate must not be older than 30 years. The program is open to applicants from all countries."),
            PROFILE, TODAY)
        self.assertEqual(verdict.bucket, WORTH, verdict)

    def test_erasmus_mundus_is_worth_checking(self):
        verdict = classify(post(
            "Fully Funded Erasmus Mundus Scholarship in Europe 2027–2029",
            "Students from all nationalities can apply. Medium of instruction certificate accepted."), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, WORTH, verdict)
        self.assertIn("may not need IELTS/TOEFL", verdict.good_signs)

    def test_age_limit_equal_to_your_age_is_a_warning(self):
        verdict = classify(post("Leadership Fellowship 2027 in Germany | Fully Funded",
                                "Applicants must not be older than 25 years."), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, WORTH)
        self.assertTrue(any("age limit 25" in w for w in verdict.warnings))

    def test_age_range_written_as_age_limit(self):
        verdict = classify(post("CEPS Climate Leadership Program in Belgium 2026-27 (Fully Funded)",
                                "Eligible countries: All countries\nAge limit: 20–30 years"), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, WORTH, verdict)

    def test_cross_links_to_other_posts_are_ignored(self):
        verdict = classify(post("Netherlands Government Scholarship 2027-28 | NL Scholarship",
                                "A scholarship of 5,000 euros.\nCheck GLOCAL Erasmus Mundus Scholarship 2027-2029 (Fully Funded)"),
                           PROFILE, TODAY)
        self.assertNotIn("says fully funded", verdict.good_signs)
        self.assertEqual(verdict.bucket, MAYBE, verdict)

    def test_minimum_age_is_not_a_limit(self):
        verdict = classify(post("Fellowship 2027 in Canada | Fully Funded", "Applicants must not be under 18 years old."),
                           PROFILE, TODAY)
        self.assertEqual(verdict.bucket, WORTH, verdict)

    def test_non_eu_wording_is_not_a_citizenship_restriction(self):
        verdict = classify(post("Maastricht University NL-High Potential Scholarship 2027 | Fully Funded",
                                "Non-EU/EEA citizens can apply. EU/EEA citizens are not eligible."), PROFILE, TODAY)
        self.assertNotEqual(verdict.bucket, SKIP, verdict)

    def test_conference_is_only_have_a_look_and_fee_is_flagged(self):
        verdict = classify(post("One Future Conference 2027 in Toronto, Canada | Fully Funded",
                                "Fully Funded category: application fee of $24.99 CAD."), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, MAYBE, verdict)
        self.assertTrue(any("fee or deposit" in w for w in verdict.warnings), verdict)
        self.assertTrue(any("short event" in w for w in verdict.warnings), verdict)

    def test_funded_seats_events_are_skipped(self):
        verdict = classify(post("London Youth Diplomacy Forum 2027 in UK | 40 Fully Funded Seats"), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, SKIP, verdict)

    def test_experience_requirement_is_a_warning(self):
        verdict = classify(post("Chevening Scholarship 2027 in the UK | Fully Funded",
                                "You must have at least two years of work experience."), PROFILE, TODAY)
        self.assertTrue(any("two years" in w for w in verdict.warnings), verdict)

    def test_no_place_is_have_a_look(self):
        verdict = classify(post("Global Online Leadership Course 2027"), PROFILE, TODAY)
        self.assertEqual(verdict.bucket, MAYBE)


if __name__ == "__main__":
    unittest.main()
