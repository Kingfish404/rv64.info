"""Inline upstream CSS with system fonts and vector icons so pages work offline without binary assets."""
from hashlib import sha256
from pathlib import Path
import re
from urllib.parse import quote

ROOT=Path(__file__).resolve().parent.parent
ASSETS=ROOT/"site/vendor"
TABLE=("datatables","select","rowgroup","colorbox","table")
HOME=("default",)

SVG_ICONS={
	"sort_both.png": "<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M5 6.5L8 3l3 3.5zM5 9.5L8 13l3-3.5z' fill='#7b8ea3'/></svg>",
	"sort_asc.png": "<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M5 6.5L8 3l3 3.5z' fill='#003262'/><path d='M5 9.5L8 13l3-3.5z' fill='#c1cedb'/></svg>",
	"sort_desc.png": "<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M5 6.5L8 3l3 3.5z' fill='#c1cedb'/><path d='M5 9.5L8 13l3-3.5z' fill='#003262'/></svg>",
	"sort_asc_disabled.png": "<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M5 6.5L8 3l3 3.5z' fill='#b4c2d0'/></svg>",
	"sort_desc_disabled.png": "<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 16 16'><path d='M5 9.5L8 13l3-3.5z' fill='#b4c2d0'/></svg>",
}


def inline_image(match):
	name=match[1]
	svg=SVG_ICONS.get(name)
	if svg is None:
		return "none"
	return 'url("data:image/svg+xml,'+quote(svg,safe="=:/,;")+'")'


def css(name):
	s=(ASSETS/(name+".css")).read_text()
	s=re.sub(r"""url\(["']?(?:\.\./)?images/([\w.-]+)["']?\)""",inline_image,s)
	assert not re.search(r"url\((?!\"?data:image/svg\+xml)",s),name
	return "/* "+name+".css */\n"+s


def bundle(home=False):
	for line in (ASSETS/"SHA256SUMS").read_text().splitlines():
		h,name=line.split()
		assert sha256((ASSETS/name).read_bytes()).hexdigest()==h,name
	names=HOME if home else TABLE
	notices=["CREDITS",*([] if home else [n+".LICENSE" for n in TABLE[:-1]])]
	text="\n".join((ASSETS/f).read_text() for f in notices).replace("*/","* /")
	palette=(ASSETS.parent/"palette.css").read_text()
	return "/*\n"+text+"\n*/\n"+"\n".join(css(n) for n in names)+"\n"+palette
