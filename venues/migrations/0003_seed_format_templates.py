from django.db import migrations

TEMPLATES = [
    dict(
        name="IEEE Conference Proceedings",
        family="ieee",
        page_size="letter",
        columns=2,
        font_keywords="times, nimbusrom, timesnewroman, txtt, mathptmx, tex gyre termes",
        min_font_size_pt="10.0",
        margins_note="Top 0.75in, side 0.625in, column width ~3.5in, gutter 0.17in (IEEEtran conference class).",
        page_limit=6,
        exclude_references_from_page_limit=False,
        reference_style="IEEE numbered, in order of citation, e.g. [1], [2].",
        enforce_reference_style=True,
        template_url="https://www.ieee.org/conferences/publishing/templates.html",
        notes="Typical 6-page limit - adjust to match this venue's exact call for papers.",
    ),
    dict(
        name="IEEE Transactions / Journal",
        family="ieee",
        page_size="letter",
        columns=2,
        font_keywords="times, nimbusrom, timesnewroman, txtt, mathptmx, tex gyre termes",
        min_font_size_pt="10.0",
        margins_note="Top 0.75in, side 0.625in, column width ~3.5in, gutter 0.17in (IEEEtran journal class).",
        page_limit=None,
        exclude_references_from_page_limit=False,
        reference_style="IEEE numbered, in order of citation, e.g. [1], [2].",
        enforce_reference_style=True,
        template_url="https://www.ieee.org/conferences/publishing/templates.html",
        notes="No fixed page limit by default; set one if this journal enforces a length cap.",
    ),
    dict(
        name="ACM Proceedings (acmart / sigconf)",
        family="acm",
        page_size="letter",
        columns=2,
        font_keywords="libertine, linuxlibertine, times, nimbusrom",
        min_font_size_pt="9.0",
        margins_note="Standard acmart sigconf margins - do not alter the class file's geometry.",
        page_limit=None,
        exclude_references_from_page_limit=False,
        reference_style="ACM Reference Format, numbered citations.",
        enforce_reference_style=True,
        template_url="https://www.acm.org/publications/proceedings-template",
        notes="Set a page limit to match this venue's exact call for papers.",
    ),
    dict(
        name="AAAI",
        family="aaai",
        page_size="letter",
        columns=2,
        font_keywords="times, nimbusrom, timesnewroman",
        min_font_size_pt="10.0",
        margins_note="Per the AAAI Author Kit - do not alter the class file's geometry.",
        page_limit=7,
        exclude_references_from_page_limit=False,
        reference_style="Per the current AAAI Author Kit (aaai.org/authorkit).",
        enforce_reference_style=False,
        template_url="https://aaai.org/authorkit/",
        notes="AAAI has changed citation style across years; reference-format check left off. "
              "Typical 7-page limit - adjust to match this venue's exact call for papers.",
    ),
    dict(
        name="NeurIPS",
        family="neurips",
        page_size="letter",
        columns=1,
        font_keywords="times, nimbusrom, computer modern, lmroman, cmr",
        min_font_size_pt="10.0",
        margins_note="Single-column neurips.sty layout - do not alter the class file's geometry.",
        page_limit=9,
        exclude_references_from_page_limit=True,
        reference_style="Either numbered or author-year (natbib) - not strictly enforced.",
        enforce_reference_style=False,
        template_url="https://neurips.cc/Conferences/2025/PaperInformation/StyleFiles",
        notes="Main-body page limit excludes references/appendix. Adjust to match this year's call for papers.",
    ),
    dict(
        name="ICLR",
        family="iclr",
        page_size="letter",
        columns=1,
        font_keywords="times, nimbusrom, computer modern, lmroman, cmr",
        min_font_size_pt="10.0",
        margins_note="Single-column iclr.sty layout (NeurIPS-derived) - do not alter the class file's geometry.",
        page_limit=9,
        exclude_references_from_page_limit=True,
        reference_style="Either numbered or author-year (natbib) - not strictly enforced.",
        enforce_reference_style=False,
        template_url="https://iclr.cc/Conferences/2025/CallForPapers",
        notes="Main-body page limit excludes references/appendix. Adjust to match this year's call for papers.",
    ),
]


def seed_templates(apps, schema_editor):
    FormatTemplate = apps.get_model("venues", "FormatTemplate")
    for data in TEMPLATES:
        FormatTemplate.objects.get_or_create(name=data["name"], defaults=data)


def remove_templates(apps, schema_editor):
    FormatTemplate = apps.get_model("venues", "FormatTemplate")
    FormatTemplate.objects.filter(name__in=[t["name"] for t in TEMPLATES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("venues", "0002_formattemplate_venue_format_check_enforced_and_more"),
    ]

    operations = [
        migrations.RunPython(seed_templates, remove_templates),
    ]
