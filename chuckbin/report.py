"""A tiny report builder: the same blocks rendered to Markdown and to a standalone HTML page."""

import html
from pathlib import Path


class Report:
    def __init__(self, title):
        self.title = title
        self.blocks = []

    def h(self, text, level=2):
        self.blocks.append(("h", level, text))

    def p(self, text):
        self.blocks.append(("p", text))

    def bullets(self, items):
        self.blocks.append(("ul", list(items)))

    def note(self, text):
        self.blocks.append(("note", text))

    def table(self, df, floatfmt="{:.3g}"):
        rows = [[floatfmt.format(v) if isinstance(v, float) else str(v) for v in r] for r in df.itertuples(index=False)]
        self.blocks.append(("table", [str(c) for c in df.columns], rows))

    def image(self, file_name, alt):
        self.blocks.append(("img", file_name, alt))

    def markdown(self):
        out = [f"# {self.title}", ""]
        for b in self.blocks:
            kind = b[0]
            if kind == "h":
                out += ["#" * b[1] + " " + b[2], ""]
            elif kind == "p":
                out += [b[1], ""]
            elif kind == "note":
                out += ["> " + b[1], ""]
            elif kind == "ul":
                out += [f"- {i}" for i in b[1]] + [""]
            elif kind == "table":
                cols, rows = b[1], b[2]
                out += ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
                out += ["| " + " | ".join(r) + " |" for r in rows] + [""]
            elif kind == "img":
                out += [f"![{b[2]}]({b[1]})", ""]
        return "\n".join(out)

    def html(self):
        e = html.escape
        out = ["<!DOCTYPE html><html><head><meta charset='utf-8'>",
               f"<title>{e(self.title)}</title><style>",
               "body{font-family:Segoe UI,Helvetica,Arial,sans-serif;max-width:1100px;margin:32px auto;"
               "padding:0 20px;color:#222;line-height:1.5}",
               "table{border-collapse:collapse;margin:8px 0 18px}td,th{border:1px solid #ddd;padding:4px 10px;"
               "font-size:14px;text-align:left}th{background:#f4f4f4}img{max-width:100%;margin:6px 0 18px}",
               ".note{background:#fff7e0;border-left:4px solid #e0a800;padding:8px 14px}</style></head><body>",
               f"<h1>{e(self.title)}</h1>"]
        for b in self.blocks:
            kind = b[0]
            if kind == "h":
                out.append(f"<h{b[1]}>{e(b[2])}</h{b[1]}>")
            elif kind == "p":
                out.append(f"<p>{e(b[1])}</p>")
            elif kind == "note":
                out.append(f"<p class='note'>{e(b[1])}</p>")
            elif kind == "ul":
                out.append("<ul>" + "".join(f"<li>{e(i)}</li>" for i in b[1]) + "</ul>")
            elif kind == "table":
                out.append("<table><tr>" + "".join(f"<th>{e(c)}</th>" for c in b[1]) + "</tr>")
                out += ["<tr>" + "".join(f"<td>{e(v)}</td>" for v in r) + "</tr>" for r in b[2]]
                out.append("</table>")
            elif kind == "img":
                out.append(f"<img src='{e(b[1])}' alt='{e(b[2])}'>")
        out.append("</body></html>")
        return "\n".join(out)

    def save(self, folder, stem="report"):
        folder = Path(folder)
        (folder / f"{stem}.md").write_text(self.markdown(), encoding="utf-8")
        (folder / f"{stem}.html").write_text(self.html(), encoding="utf-8")
        return folder / f"{stem}.html"
