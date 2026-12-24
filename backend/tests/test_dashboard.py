from app import dashboard


def test_opportunity_source_reads_each_channel():
    assert dashboard.opportunity_source({"sourceType": "careerjet", "sourceLabel": "Careerjet import"}) == "CareerJet"
    assert dashboard.opportunity_source({"sourceType": "web_search", "sourceLabel": "Exa import"}) == "Exa"
    assert dashboard.opportunity_source({"postedByEmployer": True, "sourceLabel": "Employer listing · abc"}) == "Employer"
    assert dashboard.opportunity_source({"sourceLabel": "Career Centre listing"}) == "Career Centre"
    assert dashboard.opportunity_source({}) == "Career Centre"


def test_location_label_keeps_the_city():
    assert dashboard.location_label("Kuala Lumpur, Malaysia") == "Kuala Lumpur"
    assert dashboard.location_label("  ") == "Not stated"
    assert dashboard.location_label(None) == "Not stated"


def test_guides_and_skills_share_one_category():
    assert dashboard.resource_group("guides") == dashboard.resource_group("skills") == "Skills & guides"
    assert dashboard.resource_group("videos") == "Videos"
    assert dashboard.resource_group("unknown") == "Other"


def test_booking_stages():
    assert [dashboard.booking_stage(status) for status in ("queued", "pending", "rescheduled")] == ["Waiting"] * 3
    assert dashboard.booking_stage("accepted") == "Confirmed"
    assert dashboard.booking_stage("completed") == "Done"
    assert dashboard.booking_stage("cancelled") == dashboard.booking_stage("rejected") == "Closed"


def test_home_country_is_tidied():
    assert dashboard.home_country({"homeCountry": "  Eritrea "}) == "Eritrea"
    assert dashboard.home_country({}) == ""
