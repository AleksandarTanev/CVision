import io

from app.services.skill_matcher import load_taxonomy

# The synthetic CV in conftest.py reads:
#   "Jane Example - Python developer. Skills: Python, Flask, SQL."
# The job text is worded differently, so job and CV excerpts can be told apart.
JOB = "Our team needs Python, Flask, SQL and Docker experience for this role."
ALL_MATCHED_JOB = "Our team needs Python, Flask and SQL skills for this backend role."
NO_SKILLS_JOB = "We need a friendly gardener who enjoys roses, hedges and long walks outside."


def post(client, pdf_bytes, description=JOB, title=None, filename="cv.pdf"):
    data = {"cv_file": (io.BytesIO(pdf_bytes), filename), "job_description": description}
    if title is not None:
        data["job_title"] = title
    return client.post("/analyze", data=data, content_type="multipart/form-data")


def part(html, element_id, end_tag):
    """Return the HTML from the element with this id up to the next end_tag."""
    start = html.index(f'id="{element_id}"')
    return html[start : html.index(end_tag, start)]


def test_matched_table_shows_job_and_cv_excerpts(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    matched = part(html, "matched-skills", "</table>")
    assert "Python developer" in matched  # from the CV
    assert "Our team needs Python" in matched  # from the job


def test_not_evidenced_table_shows_job_excerpt(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    not_evidenced = part(html, "not-evidenced-skills", "</table>")
    assert "Docker" in not_evidenced
    assert "Docker experience" in not_evidenced


def test_excerpts_are_escaped(client, cv_pdf):
    job = "Our team needs Python, Flask, SQL and <img src=x onerror=alert(1)> Docker experience."
    html = post(client, cv_pdf, description=job).get_data(as_text=True)
    assert "&lt;img src=x" in html
    assert "<img src=x" not in html


def test_coverage_has_an_accessible_progress_bar(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    assert 'role="progressbar"' in html
    assert 'aria-valuenow="75.0"' in html


def test_similarity_is_explained(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    assert "How much the wording of the two texts overlaps" in html


def test_message_when_every_job_skill_is_matched(client, cv_pdf):
    html = post(client, cv_pdf, description=ALL_MATCHED_JOB).get_data(as_text=True)
    assert "100.0%" in html
    assert "Every recognized job skill is mentioned in your CV." in html


def test_no_recognized_skills_suggests_a_more_detailed_description(client, cv_pdf):
    html = post(client, cv_pdf, description=NO_SKILLS_JOB).get_data(as_text=True)
    assert "N/A" in html
    assert "more detailed description" in html


def test_limitations_note_is_shown(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    limitations = part(html, "limitations", "</ul>")
    assert "not that you are proficient" in limitations
    assert "not a hiring prediction" in limitations


def test_taxonomy_version_is_shown(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    assert f"version {load_taxonomy().version}" in html


def test_uploaded_file_name_is_not_shown(client, cv_pdf):
    html = post(client, cv_pdf, filename="Jane_Example_private_CV.pdf").get_data(as_text=True)
    assert "Jane_Example_private_CV" not in html


def test_stop_words_only_show_na_for_both_scores(client, make_pdf):
    # Nothing is left after removing stop words: no skills and an empty vocabulary.
    pdf = make_pdf(["the and of it is"])
    job = "the and of it is a an the and of it is a an the and of it is"
    html = post(client, pdf, description=job).get_data(as_text=True)
    assert html.count("N/A") == 2


def test_feedback_cards_are_shown(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    feedback = part(html, "feedback", 'id="limitations"')
    assert "3 of the 4 recognized skills" in feedback  # summary
    assert "Your CV mentions Python" in feedback  # a strength
    assert "The job mentions Docker" in feedback  # a gap
    assert "add truthful evidence" in feedback  # a recommendation


def test_analysis_mode_is_shown(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    assert "Rule-based feedback" in html


def test_contact_details_from_the_cv_are_not_shown(client, make_pdf):
    pdf = make_pdf(["Contact jane@example.com +359 88 123 4567 Python developer"])
    html = post(client, pdf).get_data(as_text=True)
    assert "jane@example.com" not in html
    assert "123 4567" not in html


def test_new_analysis_link(client, cv_pdf):
    html = post(client, cv_pdf).get_data(as_text=True)
    assert 'href="/">New analysis</a>' in html
