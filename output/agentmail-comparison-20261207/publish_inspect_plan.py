"""Replace only the Inspect section; preserve all earlier experiment pages."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import shutil

from pypdf import PdfReader, PdfWriter

from build_inspect_plan import build_inspect_pages, INSPECT_TITLES, DOCS
from build_setup_pages import OUT, ROOT

PDF = ROOT / 'output/pdf/agentmail-statistics-20261207.pdf'
STANDALONE = ROOT / 'output/pdf/agentmail-inspect-plan-20261207.pdf'
BACKUP = PDF.parent / 'archive/agentmail-statistics-20261207-before-agent-interfaces-23pages.pdf'
PLAN_BACKUP = PDF.parent / 'archive/agentmail-inspect-plan-20261207-before-agent-interfaces-5pages.pdf'
PREFIX = 18


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def signature(page):
    return {
        'content': sha256(page.get_contents().get_data()).hexdigest(),
        'images': [sha256(image.data).hexdigest() for image in page.images],
        'media': list(page.mediabox), 'crop': list(page.cropbox),
        'text': page.extract_text(),
    }


def main():
    old = PdfReader(PDF)
    assert len(old.pages) >= PREFIX
    if not BACKUP.exists():
        assert len(old.pages) == 23
        shutil.copy2(PDF, BACKUP)
    if not PLAN_BACKUP.exists():
        shutil.copy2(STANDALONE, PLAN_BACKUP)
    old_signatures = [signature(p) for p in old.pages[:PREFIX]]
    pages = build_inspect_pages()
    plan = (OUT/'inspect-integration-plan.json').read_bytes()

    standalone = PdfWriter()
    for i, page in enumerate(pages):
        standalone.add_page(page)
        standalone.add_outline_item(INSPECT_TITLES[i], i)
    standalone.add_attachment('inspect-integration-plan.json', plan)
    standalone.add_metadata({'/Title': 'AgentMail on Inspect: Agent, Solver and intervention interfaces',
                             '/Subject': 'Proposed interface design; no live evaluation launched'})
    standalone_path = OUT/'inspect-integration-plan.pdf'
    standalone.write(standalone_path)

    writer = PdfWriter()
    writer.append(old, pages=(0, PREFIX), import_outline=True)
    for i, page in enumerate(pages):
        writer.add_page(page)
        writer.add_outline_item(INSPECT_TITLES[i], PREFIX+i)
    for name, values in old.attachments.items():
        if name != 'inspect-integration-plan.json':
            for value in values:
                writer.add_attachment(name, value)
    writer.add_attachment('inspect-integration-plan.json', plan)
    writer.add_metadata(dict(old.metadata))
    writer.add_metadata({'/Title': 'AgentMail experiment and proposed Inspect Agent integration'})
    pending = PDF.with_name('.agentmail-statistics-interfaces.pdf')
    writer.write(pending)

    check = PdfReader(pending)
    assert len(check.pages) == PREFIX+len(pages) == 29
    assert [signature(p) for p in check.pages[:PREFIX]] == old_signatures
    assert set(check.attachments) == set(old.attachments)
    for name, values in old.attachments.items():
        if name != 'inspect-integration-plan.json':
            assert check.attachments[name] == values
    assert len(check.outline) == len(check.pages)
    assert [p.extract_text() for p in check.pages[PREFIX:]] == [p.extract_text() for p in pages]
    links = sorted({str(a.get_object()['/A']['/URI'])
                    for p in check.pages[PREFIX:] for a in p.get('/Annots', [])
                    if '/A' in a.get_object() and '/URI' in a.get_object()['/A']})
    assert DOCS['agent_solver'] in links and DOCS['mail_send'] in links
    pending.replace(PDF)
    shutil.copy2(standalone_path, STANDALONE)

    manifest_path = OUT/'pdf-update-manifest.json'
    manifest = json.loads(manifest_path.read_text())
    manifest.update(updated_at=datetime.now(timezone.utc).isoformat(), updated_sha256=digest(PDF),
                    pages=len(check.pages), prior_report_backup=str(BACKUP),
                    inspect_plan_pages=list(range(PREFIX+1, len(check.pages)+1)),
                    inspect_plan_status='Proposed Agent + Solver interfaces; production integration not implemented',
                    inspect_interface_pages=list(range(20, 26)),
                    inspect_standalone=str(STANDALONE), inspect_standalone_pages=len(pages))
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n')
    validation = {
        'pages': len(check.pages), 'inspect_pages': list(range(19, 30)),
        'new_interface_pages': list(range(20, 26)), 'standalone_pages': len(pages),
        'bookmarks': len(check.outline), 'attachments': len(check.attachments),
        'first_18_pages_content_images_and_bounds_preserved': True,
        'original_evidence_attachments_preserved': True,
        'plan_attachment_updated': True, 'plan_is_proposed': True,
        'pilot_runs': 24, 'proposed_plain_runs': 960,
        'illustrative_four_arm_runs': 3840, 'documentation_links': links,
        'running_headers': False, 'running_footers': False, 'page_numbers': False,
        'pdf_sha256': digest(PDF), 'standalone_sha256': digest(STANDALONE),
        'visually_reviewed_pages': [],
    }
    (OUT/'inspect-plan-validation.json').write_text(json.dumps(validation, indent=2)+'\n')
    print(json.dumps({'pdf': str(PDF), 'pages': len(check.pages),
                      'standalone': str(STANDALONE), 'standalone_pages': len(pages),
                      'first_18_preserved': True}, indent=2))


if __name__ == '__main__':
    main()
