"""Generate fixed, inspectable RV64 loops. No executable memory is allocated at run time."""
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import json
import sys


@dataclass(frozen=True)
class Shape:
	sew: int = 0
	lmul: str = ""
	avl: int = 0   # -1 = VLMAX
	policy: str = ""

	@property
	def vtype(self):
		return f"e{self.sew},{self.lmul},{self.policy}"

	def setup(self):
		if self.avl == -1:
			return f"vsetvli a6,zero,{self.vtype}"
		return f"vsetivli a6,{self.avl},{self.vtype}"


@dataclass(frozen=True)
class Case:
	family: str
	name: str
	shape: Shape
	variant: str
	ext: str
	tp: str
	lat: str = ""
	path: str = ""
	init: str = "int"
	unit: str = "inst"
	unroll: int = 96
	group: int = 1
	prepare: str = ""


cases = []


def add(family, name, tp, lat="", path="", *, shape=Shape(), variant="", ext="gc", **kwargs):
	cases.append(Case(family, name, shape, variant, ext, tp, lat, path, **kwargs))


def scalar():
	# @ is the rotating destination. A latency kernel always uses the first one.
	for ext, ops in {
		"gc": "add sub sll slt sltu xor srl sra or and addw subw sllw srlw sraw",
		"m": "mul mulh mulhu mulhsu mulw",
		"zba": "add.uw sh1add sh2add sh3add sh1add.uw sh2add.uw sh3add.uw",
		"zbb": "andn orn xnor min max minu maxu rol ror rolw rorw",
		"zbc": "clmul clmulh clmulr",
		"zbs": "bset bclr binv bext",
		"zicond": "czero.eqz czero.nez",
	}.items():
		for op in ops.split():
			add("int", op, f"{op} @,a2,a3", f"{op} @,@,a3", "rs1→rd", ext=ext)
			if op in "sub sll srl sra ror sh1add sh2add sh3add czero.eqz czero.nez".split():
				add("int", op, f"{op} @,a2,a3", f"{op} @,a2,@", "rs2→rd", ext=ext, variant="rs2")
	for ext, ops in {
		"gc": "addi slti sltiu xori ori andi slli srli srai addiw slliw srliw sraiw",
		"zbb": "rori roriw", "zba": "slli.uw", "zbs": "bseti bclri binvi bexti",
	}.items():
		for op in ops.split():
			add("int", op, f"{op} @,a2,7", f"{op} @,@,7", "rs1→rd", ext=ext)
	for op in "clz ctz cpop clzw ctzw cpopw sext.b sext.h zext.h orc.b rev8".split():
		add("int", op, f"{op} @,a2", f"{op} @,@", "rs1→rd", ext="zbb")
	for op in ("lui", "auipc"):
		add("int", op, f"{op} @,123")
	for op in "div divu divw divuw rem remu remw remuw".split():
		div = op.startswith("div")
		add("int", op, f"{op} @,a2,a3", f"{op} @,a2,@" if div else "",
			"rs2→rd" if div else "", ext="m", init="div32" if op.endswith("w") else "div64")
		add("int", op, "|".join(f"{op} @,{r},a3" for r in ("a2", "a5", "a6", "a7")),
			variant="4-inputs", ext="m", init="div32" if op.endswith("w") else "div64",
			prepare="srli a5,a2,5;srli a6,a2,11;srli a7,a2,16")
	for op in "c.add c.addi c.addw c.and c.or c.xor c.sub c.subw c.slli c.srli c.srai c.andi".split():
		arg = "3" if op.endswith("i") else "a3"
		add("compressed", op, f"{op} @,{arg}", f"{op} @,{arg}", "rd→rd", ext="c", init="compact")
	for op in "beq bne blt bge bltu bgeu".split():
		for take in (False, True):
			# A forward target after one skipped 32-bit nop for taken branches.
			args = "a3,a3" if (op in ("beq", "bge", "bgeu")) == take else "a3,a2"
			if op == "bne" and take:
				args = "a2,a3"
			add("branch", op, f"{op} {args},2f;" + ("nop;" if take else "") + "2:",
				variant="taken" if take else "fallthrough")
	add("branch", "jal", "jal zero,2f;nop;2:", variant="taken")
	add("branch", "jalr", "auipc t6,0;jalr zero,12(t6);nop", variant="auipc+jalr", unit="pair")
	for op in "lb lbu lh lhu lw lwu ld sb sh sw sd flw fld fsw fsd".split():
		dest = "%" if op.startswith("f") else "@"
		add("memory", op, f"{op} {dest},#(a1)", "ld @,0(@)" if op == "ld" else "",
			"addr→rd" if op == "ld" else "", init="ptr" if op == "ld" else "int")
	for suffix in ("w", "d"):
		for op in ("amoswap", "amoadd", "amoxor", "amoand", "amoor", "amomin", "amomax", "amominu", "amomaxu"):
			for order in ("", ".aqrl") if op in ("amoadd", "amoswap") else ("",):
				name = f"{op}.{suffix}{order}"
				add("atomic", name, f"{name} @,a3,(&)", variant="8-lines", ext="a")
		add("atomic", f"lr.{suffix}+sc.{suffix}", f"lr.{suffix} @,(a1);sc.{suffix} @,a3,(a1)",
			unit="pair", variant="same-line", ext="a")
	for args in ("r,r", "w,w", "rw,rw", "iorw,iorw"):
		add("order", "fence", f"fence {args}", variant=args)
	add("order", "fence.i", "fence.i")
	add("order", "frflags", "frflags @")
	add("order", "fsflags", "fsflags @,zero")
	add("order", "rdtime", "rdtime @")
	for suffix, size in zip("hsd", (16, 32, 64)):
		init = f"fp{size}"
		ext = "zfh" if size == 16 else suffix
		for op in "fadd fsub fmul fdiv fmin fmax fsgnj fsgnjn fsgnjx".split():
			name = op + "." + suffix
			src = "fa0,%" if op == "fdiv" else "%,fa1"
			add("fp", name, f"{name} %,fa0,fa1", f"{name} %,{src}",
				"rs2→rd" if op == "fdiv" else "rs1→rd", init=init, ext=ext)
		for op in "fmadd fmsub fnmadd fnmsub".split():
			name = op + "." + suffix
			add("fp", name, f"{name} %,fa0,fa1,fa2", f"{name} %,fa0,fa1,%", "rs3→rd", init=init, ext=ext)
			if op == "fmadd":
				add("fp", name, f"{name} %,fa0,fa1,fa2", f"{name} %,%,fa1,fa2", "rs1→rd",
					init=init, ext=ext, variant="rs1")
		name = "fsqrt." + suffix
		add("fp", name, f"{name} %,fa0", f"{name} %,%", "rs1→rd", ext=ext, init=init)
		for op in "feq flt fle fclass".split():
			name = op + "." + suffix
			add("fp", name, f"{name} @,fa0" + ("" if op == "fclass" else ",fa1"), ext=ext, init=init)
		for int_type in ("w", "wu", "l", "lu"):
			for dst, src, args in ((suffix, int_type, "%,a2"), (int_type, suffix, "@,fa0")):
				name = f"fcvt.{dst}.{src}"
				add("fp", name, f"{name} {args}", ext=ext, init=init)
		kind = "w" if suffix == "s" else suffix
		for dst, src, args in (("x", kind, "@,fa0"), (kind, "x", "%,a2")):
			name = f"fmv.{dst}.{src}"
			add("fp", name, f"{name} {args}", init=init, ext=ext)
	for name in ("fcvt.s.d", "fcvt.d.s"):
		add("fp", name, f"{name} %,fa0", init="fp64" if name.endswith("d") else "fp32", ext="d")
	for name in "fli.s fli.d fminm.s fmaxm.s fminm.d fmaxm.d fround.s fround.d froundnx.s froundnx.d".split():
		args = "%,1.0" if name.startswith("fli") else ("%,fa0" if name.startswith("fround") else "%,fa0,fa1")
		add("fp", name, f"{name} {args}", init="fp32" if name.endswith("s") else "fp64", ext="zfa")
	add("control", "nop", "nop")
	add("control", "loop", "", unit="loop", unroll=1)


def vector(s, full):
	"""Common 128-bit JIT shape gets the full catalog. Sweep key operations elsewhere."""
	w = s.sew

	def emit(family, name, args, chain="", path="vs2→vd", *, fp=False, ext="v", **kwargs):
		if fp and w == 16 and ext == "v":
			ext = "zvfh"
		if fp:
			kwargs.setdefault("init", f"fp{w}")
		add(family, name, name + " " + args, name + " " + chain if chain else "",
			path if chain else "", shape=s, ext=ext, **kwargs)

	def binary(ops, kinds="vv", family="v-int", *, fp=False, ext="v"):
		for op in ops.split():
			for kind in kinds.split():
				y = {"vv": "v24", "vx": "a3", "vi": "3", "vf": "fa1"}[kind]
				emit(family, f"{op}.{kind}", f"@,v16,{y}", f"@,@,{y}", fp=fp, ext=ext)

	binary("vadd vmul vand")
	if not full:
		binary("vsll vxor vmax")
		emit("v-int", "vdiv.vv", "@,v16,v24", "@,v16,@", "vs1→vd", init=f"div{w}")
		if w >= 16:
			emit("v-fp", "vfdiv.vv", "@,v16,v24", "@,v16,@", "vs1→vd", fp=True)
			emit("v-fp", "vfsqrt.v", "@,v16", "@,@", fp=True)
			emit("v-reduce", "vfredosum.vs", "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]", fp=True)
	emit("v-mac", "vmacc.vv", "@,v16,v24", "@,v16,v24", "vd→vd")
	emit("v-permute", "vrgather.vv", "@,v16,v24", init="index")
	emit("v-permute", "vslideup.vi", "@,v16,1")
	emit("v-permute", "vslidedown.vi", "@,v16,1", "@,@,1")
	emit("v-reduce", "vredsum.vs", "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]")
	emit("v-mask", "vmseq.vv", "@,v16,v24")
	emit("v-memory", f"vle{w}.v", "@,(&)")
	emit("v-memory", f"vse{w}.v", "v16,(&)")
	if w >= 16:
		binary("vfadd vfmul", family="v-fp", fp=True)
		emit("v-fp", "vfmacc.vv", "@,v16,v24", "@,v16,v24", "vd→vd", fp=True)
		emit("v-reduce", "vfredusum.vs", "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]", fp=True)
	if not full:
		return
	binary("vadd vand", "vx vi")
	binary("vmul", "vx")
	binary("vsub vmin vmax vminu vmaxu vmulh vmulhu vmulhsu", "vv vx")
	binary("vor vxor vsll vsrl vsra", "vv vx vi")
	binary("vrsub", "vx vi")
	binary("vsadd vsaddu vssrl vssra", "vv vx vi", "v-fixed")
	binary("vssub vssubu vaadd vaaddu vasub vasubu vsmul", "vv vx", "v-fixed")
	for op in "vdiv vdivu vrem vremu".split():
		div = op.startswith("vdiv")
		emit("v-int", f"{op}.vv", "@,v16,v24", "@,v16,@" if div else "", "vs1→vd", init=f"div{w}")
		emit("v-int", f"{op}.vx", "@,v16,a3", init=f"div{w}")
	for op in ("vadd.vv", "vmul.vv"):
		for suffix, prep in (("none", "vmclr.m v0"), ("all", "vmset.m v0")):
			emit("v-policy", op, "@,v16,v24,v0.t", "@,@,v24,v0.t", variant=f"mask-{suffix}", prepare=prep)
	for op in "vmacc vnmsac vmadd vnmsub".split():
		for kind, a in (("vv", "v16"), ("vx", "a3")):
			if op != "vmacc" or kind != "vv":
				emit("v-mac", f"{op}.{kind}", f"@,{a},v24", f"@,{a},v24", "vd→vd")
	for op in "vredand vredor vredxor vredmin vredminu vredmax vredmaxu".split():
		emit("v-reduce", op + ".vs", "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]")
	for op in "vmseq vmsne vmslt vmsltu vmsle vmsleu vmsgt vmsgtu".split():
		for kind, src in (("vv", "v24"), ("vx", "a3"), ("vi", "3")):
			if (kind == "vv" and (op.startswith("vmsgt") or op == "vmseq")) or (kind == "vi" and op.startswith("vmslt")):
				continue
			emit("v-mask", f"{op}.{kind}", f"@,v16,{src}")
	for op in "vmand vmnand vmandn vmxor vmor vmnor vmorn vmxnor".split():
		emit("v-mask", op + ".mm", "@,v16,v24", "@,@,v24")
	for op in "vmsbf.m vmsif.m vmsof.m viota.m".split():
		emit("v-mask", op, "@,v0")
	emit("v-mask", "vid.v", "@")
	for op in ("vcpop.m", "vfirst.m"):
		emit("v-mask", op, "!,v0")
	for op in ("vadc", "vmadc", "vmerge", "vsbc", "vmsbc"):
		for kind, src in (("vv", "v24"), ("vx", "a3"), ("vi", "3")):
			if kind == "vi" and op.endswith("sbc"):
				continue
			emit("v-mask", f"{op}.{kind}m", f"@,v16,{src},v0", "" if op.startswith("vm") and op != "vmerge" else f"@,@,{src},v0")
	for n in (2, 4, 8):
		emit("v-permute", f"vmv{n}r.v", "@,v16", group=n)
	for name, args in (("vmv.v.v", "@,v16"), ("vmv.v.x", "@,a2"), ("vmv.v.i", "@,3"),
			("vmv.x.s", "!,v16"), ("vmv.s.x", "@,a2"), ("vmv1r.v", "@,v16"),
			("vslideup.vx", "@,v16,a5"), ("vslidedown.vx", "@,v16,a5"),
			("vslide1up.vx", "@,v16,a3"), ("vslide1down.vx", "@,v16,a3"),
			("vrgather.vi", "@,v16,1"), ("vrgather.vx", "@,v16,a5"), ("vcompress.vm", "@,v16,v0")):
		chain = args.replace("v16", "@") if name in ("vmv.v.v", "vmv1r.v", "vslidedown.vx", "vslide1down.vx") else ""
		emit("v-permute", name, args, chain, prepare="li a5,1" if "a5" in args else "")
	emit("v-permute", "vrgather.vv", "@,v16,v24", init="index", variant="reverse",
		prepare=f"vrsub.vi v24,v24,{128//w-1}")
	emit("v-permute", "vrgatherei16.vv", "@,v16,v24", init="index16")
	add("v-transfer", "vmv.s.x+vmv.x.s", "vmv.s.x @,!;vmv.x.s !,@", "vmv.s.x @,!;vmv.x.s !,@",
		"x→v→x", shape=s, unit="pair", ext="v")
	for nf in (2, 3, 4, 8):
		for op in ("vl", "vs"):
			emit("v-memory", f"{op}seg{nf}e{w}.v", "@,(&)" if op == "vl" else "v16,(&)", group=nf)
	for op in ("vlse", "vsse"):
		emit("v-memory", f"{op}{w}.v", ("@" if op == "vlse" else "v16") + ",(&),a5", prepare=f"li a5,{w//4}")
	for op in ("vluxei", "vloxei", "vsuxei", "vsoxei"):
		emit("v-memory", f"{op}{w}.v", ("@" if op.startswith("vl") else "v16") + ",(&),v24", init="offset")
	emit("v-memory", f"vle{w}ff.v", "@,(&)")
	if w == 8:
		for nf in (1, 2, 4, 8):
			emit("v-memory", f"vl{nf}re8.v", "@,(&)", group=nf)
			emit("v-memory", f"vs{nf}r.v", "v16,(&)", group=nf)
		emit("v-memory", "vlm.v", "@,(&)")
		emit("v-memory", "vsm.v", "v16,(&)")
	if w < 64:
		for op in "vwaddu vwadd vwsubu vwsub vwmul vwmulsu vwmulu".split():
			for kind, src in (("vv", "v24"), ("vx", "a3")):
				emit("v-width", f"{op}.{kind}", f"@,v16,{src}", group=2)
			if "mul" not in op:
				emit("v-width", op + ".wv", "@,v16,v24", "@,@,v24", group=2)
		emit("v-width", "vwmaccus.vx", "@,a3,v24", "@,a3,v24", "vd→vd", group=2)
		for op in "vwmacc vwmaccu vwmaccsu".split():
			emit("v-width", op + ".vv", "@,v16,v24", "@,v16,v24", "vd→vd", group=2)
			emit("v-width", op + ".vx", "@,a3,v24", "@,a3,v24", "vd→vd", group=2)
		for op in "vnsrl vnsra vnclip vnclipu".split():
			for kind, src in (("wv", "v24"), ("wx", "a3"), ("wi", "3")):
				emit("v-width", f"{op}.{kind}", f"@,v16,{src}")
		for op in ("vwredsum.vs", "vwredsumu.vs"):
			emit("v-reduce", op, "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]")
	for factor in (2, 4, 8):
		if w >= factor * 8:
			for op in ("vsext", "vzext"):
				emit("v-width", f"{op}.vf{factor}", "@,v16")
	for op in "vbrev.v vbrev8.v vrev8.v vclz.v vctz.v vcpop.v".split():
		emit("v-bit", op, "@,v16", "@,@", ext="zvbb")
	binary("vandn vrol vror", "vv vx", "v-bit", ext="zvbb")
	binary("vror", "vi", "v-bit", ext="zvbb")
	if w < 64:
		emit("v-bit", "vwsll.vi", "@,v16,3", group=2, ext="zvbb")
	if w == 64:
		binary("vclmul vclmulh", "vv vx", "v-bit", ext="zvbc")
	if w == 8:
		return
	binary("vfadd vfmul", "vf", "v-fp", fp=True)
	binary("vfsub vfmin vfmax vfsgnj vfsgnjn vfsgnjx", "vv vf", "v-fp", fp=True)
	emit("v-fp", "vfdiv.vv", "@,v16,v24", "@,v16,@", "vs1→vd", fp=True)
	emit("v-fp", "vfdiv.vf", "@,v16,fa1", "@,@,fa1", fp=True)
	for op in "vfrsub vfrdiv".split():
		emit("v-fp", op + ".vf", "@,v16,fa0", "@,@,fa0", fp=True)
	for op in "vfsqrt.v vfrec7.v vfrsqrt7.v vfclass.v".split():
		emit("v-fp", op, "@,v16", "@,@" if op != "vfclass.v" else "", fp=True)
	for op in "vfmacc vfnmacc vfmsac vfnmsac vfmadd vfnmadd vfmsub vfnmsub".split():
		for kind, src in (("vv", "v16"), ("vf", "fa0")):
			if op != "vfmacc" or kind != "vv":
				emit("v-fp", f"{op}.{kind}", f"@,{src},v24", f"@,{src},v24", "vd→vd", fp=True)
	for op in "vmfeq vmfne vmflt vmfle".split():
		emit("v-fp", op + ".vv", "@,v16,v24", fp=True)
	for op in "vfredosum vfredmax vfredmin".split():
		emit("v-reduce", op + ".vs", "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]", fp=True)
	for op in "vfcvt.xu.f.v vfcvt.x.f.v vfcvt.rtz.xu.f.v vfcvt.rtz.x.f.v vfcvt.f.xu.v vfcvt.f.x.v".split():
		emit("v-fp", op, "@,v16", fp=True)
	for op, args in (("vfmv.f.s", "%,v16"), ("vfmv.s.f", "@,fa0"), ("vfmv.v.f", "@,fa0"),
			("vfmerge.vfm", "@,v16,fa0,v0"), ("vfslide1up.vf", "@,v16,fa0"), ("vfslide1down.vf", "@,v16,fa0")):
		emit("v-transfer", op, args, fp=True)
	if w < 64:
		for op in "vfwadd.vv vfwsub.vv vfwmul.vv".split():
			emit("v-width", op, "@,v16,v24", fp=True, group=2)
		for op in "vfwmacc vfwnmacc vfwmsac vfwnmsac".split():
			emit("v-width", op + ".vv", "@,v16,v24", "@,v16,v24", "vd→vd", fp=True, group=2)
		for op in ("vfwredusum.vs", "vfwredosum.vs"):
			emit("v-reduce", op, "@,v16,v24", "@,v16,@", "vs1[0]→vd[0]", fp=True)
		for op in "vfwcvt.f.f.v vfwcvt.x.f.v vfwcvt.f.x.v vfncvt.f.f.w vfncvt.x.f.w vfncvt.f.x.w".split():
			emit("v-width", op, "@,v16", fp=True, group=2, init=f"fp{w*2 if op.startswith('vfn') else w}")


def configs():
	for w in (8, 16, 32, 64):
		s = Shape(w, "m1", 128 // w, "tu,mu")
		vector(s, True)
		for m in ("mf2", "m1", "m2", "m4", "m8"):
			if m != "mf2" or w != 64:
				vector(Shape(w, m, -1, "ta,ma"), False)
		for m in ("m1", "mf2") if w != 64 else ("m1",):
			vector(Shape(w, m, 64 // w, "tu,mu"), False)
		for policy in ("ta,ma", "ta,mu", "tu,ma", "tu,mu"):
			cfg = replace(s, policy=policy)
			for mask in ("", ",v0.t"):
				if not mask and policy == s.policy:
					continue
				for op in ("vadd.vv", "vmul.vv", "vfadd.vv", "vfmacc.vv"):
					if w < 16 and op.startswith("vf"):
						continue
					ext = "zvfh" if w == 16 and op.startswith("vf") else "v"
					init = f"fp{w}" if op.startswith("vf") else "int"
					is_mac = op == "vfmacc.vv"
					tp = f"{op} @,v16,v24{mask}"
					add("v-policy", op, tp, tp if is_mac else tp.replace("v16", "@"),
						"vd→vd" if is_mac else "vs2→vd", shape=cfg, ext=ext, init=init,
						variant="mask55" if mask else "")
				for op, reg in (("vle", "@"), ("vse", "v16")):
					name = f"{op}{w}.v"
					add("v-policy", name, f"{name} {reg},(&){mask}", shape=cfg, ext="v",
						variant="mask55" if mask else "")
		for policy in ("tu,mu", "ta,ma"):
			cfg = replace(s, policy=policy)
			setvl = f"vsetivli zero,{s.avl},{cfg.vtype}"
			add("v-config", "vsetivli", setvl, shape=cfg, ext="v", variant="same")
			add("v-config", "vsetvli", f"vsetvli zero,a2,{cfg.vtype}", shape=cfg, ext="v",
				variant="same", prepare=f"li a2,{s.avl}")
			code = ((w.bit_length() - 4) << 3) | (192 if policy == "ta,ma" else 0)
			add("v-config", "vsetvl", "vsetvl zero,a2,a3", shape=cfg, ext="v", variant="same",
				prepare=f"li a2,{s.avl};li a3,{code}")
			for op, args in (("vadd.vv", "@,v16,v24"), (f"vle{w}.v", "@,(&)")):
				add("v-config", f"vsetivli+{op}", f"{setvl};{op} {args}", shape=cfg, ext="v",
					variant="same", unit="pair")
			if w != 8:
				# Alternate a different shape with the primary one, one unit per step.
				other = f"vsetivli zero,16,e8,m1,{policy}"
				add("v-config", "vsetivli", f"{other}|{setvl}", shape=cfg, ext="v", variant="alt-e8")
				op = "vadd.vv @,v16,v24"
				add("v-config", "vsetivli+vadd.vv", f"{other};{op}|{setvl};{op}", shape=cfg,
					ext="v", variant="alt-e8", unit="pair")
			other = f"vsetivli zero,{s.avl//2},{cfg.vtype}"
			add("v-config", "vsetivli", f"{other}|{setvl}", shape=cfg, ext="v", variant="alt-vl")
			add("v-config", "vsetvli", f"vsetvli !,a2,{cfg.vtype}", f"vsetvli a2,a2,{cfg.vtype}",
				"AVL→rd", shape=cfg, ext="v", variant="rd", prepare=f"li a2,{s.avl}")
			add("v-config", "vsetvl", "vsetvl !,a2,a3", "vsetvl a2,a2,a3",
				"AVL→rd", shape=cfg, ext="v", variant="rd", prepare=f"li a2,{s.avl};li a3,{code}")
		for op in ("vadd.vv", "vsub.vv", "vmul.vv"):
			add("v-int", op, f"{op} @,v16,v24", f"{op} @,v16,@", "vs1→vd", shape=s, ext="v", variant="vs1")
		for target in ("vadd.vv @,@,v24", f"vse{w}.v @,(&)"):
			add("v-memory", f"vle{w}.v+"+target.split()[0], f"vle{w}.v @,(&);{target}", shape=s, ext="v", unit="pair")
		for width in (1, 2, 4, 8):
			ops = ";".join(f"vadd.vv v{i},v{i},v24" for i in range(4, 4+width))
			add("v-streams", "vadd.vv", ops, shape=s, variant=f"{width}-chains", ext="v", unroll=96//width,
				unit=f"block{width}")
	for ext, names in {
		"zvkned": "vaesef.vv vaesem.vv vaesdf.vv vaesdm.vv vaesz.vs",
		"zvksed": "vsm4r.vv", "zvkg": "vgmul.vv",
		"zvknha": "vsha2ms.vv vsha2ch.vv vsha2cl.vv", "zvksh": "vsm3me.vv"
	}.items():
		for op in names.split():
			args = "@,v16,v24" if op.startswith(("vsha", "vsm3")) else "@,v16"
			sm3 = op.startswith("vsm3")
			add("v-crypto", op, f"{op} {args}", "" if sm3 else f"{op} {args}", "" if sm3 else "vd→vd",
				ext=ext, shape=Shape(32, "m2" if sm3 else "m1", 8 if sm3 else 4, "ta,ma"))
	for case in list(cases):
		if case.variant or case.name not in ("add", "mul", "fadd.s", "ld", "vadd.vv", "vfmacc.vv", "vle32.v", "vrgather.vv"):
			continue
		if case.shape in (Shape(), Shape(32, "m1", 4, "tu,mu")):
			cases.append(replace(case, variant="unroll192", family="control", unroll=192))


scalar()
configs()
# t0..t6, a4..a7 are caller-saved. a0 is the loop count, a1 is an aligned
# buffer, a2:a3 are constants. Keep the 8 pointer registers away from a5.
REG = "t0 t1 t2 t3 t4 t5 t6 a4".split()
FP = [f"ft{i}" for i in range(8)]
VALUES = {
	"int": (0x6123456771234567, 0x3579bdf103050709),
	"div8": (113, 7), "div16": (0x7123, 101),
	"div32": (0x71234567, 10007), "div64": (0x7123456712345671, 1000003),
	"fp16": (0x3d00, 0x3c01), "fp32": (0x3fa00000, 0x3f800001),
	"fp64": (0x3ff4000000000000, 0x3ff0000000000001),
}


def destinations(c):
	if c.family == "atomic" and "&" in c.tp:
		return ["a5", "a6", "a7"]
	if c.init == "compact":
		return ["a4", "a5"]
	if not c.shape.sew:
		return REG
	lmul = max(c.group, 1 if c.shape.lmul == "mf2" else int(c.shape.lmul[1:]))
	# v16..23, v24..31 hold the two inputs. Leave v0 for masks except at m8.
	return [f"v{i}" for i in range(0 if lmul == 8 else lmul, 16-lmul+1, lmul)][:12]


def expand(c, template, i):
	dest = destinations(c)
	return (template.split("|")[i % len(template.split("|"))].replace("@", dest[i % len(dest)])
		.replace("!", REG[i % 8]).replace("%", FP[i % 8]).replace("&", REG[i % 8])
		.replace("#", str(64 * (i % 8))))


def kernel(c, latency):
	s = c.shape
	x, y = VALUES.get(c.init, VALUES["int"])
	prolog = [f"li a2,{x}", f"li a3,{y}"]
	arg = c.lat if latency else c.tp
	if c.init.startswith("fp") or "%" in arg:
		mov = {"fp16": "fmv.h.x", "fp32": "fmv.w.x"}.get(c.init, "fmv.d.x")
		prolog += [f"{mov} fa0,a2", f"{mov} fa1,a3", f"{mov} fa2,a2"]
		prolog += [f"{mov} {reg},a3" for reg in FP]
	for i, reg in enumerate(REG):
		if "&" in arg:
			prolog.append(f"addi {reg},a1,{i*256}")
		else:
			prolog.append(f"mv {reg}," + ("a1" if c.init == "ptr" else "a3"))
	if c.init == "compact":
		prolog.append("mv a5,a3")
	if s.sew:
		prolog += [f"vsetvli a6,zero,e{s.sew},m8,ta,ma",
			"vmv.v.x v0,a3", "vmv.v.x v8,a3", "vmv.v.x v16,a2", "vmv.v.x v24,a3"]
		if c.init in ("fp32", "fp64") and s.sew < int(c.init[2:]):
			prolog += [f"vsetvli a6,zero,e{c.init[2:]},m8,ta,ma", "vmv.v.x v16,a2"]
		if "v0" in arg:
			prolog += ["vsetvli a6,zero,e8,m1,ta,ma", "li a7,85", "vmv.v.x v0,a7"]
		if c.init == "index16":
			prolog += ["vsetvli a6,zero,e16,m2,ta,ma", "vid.v v24"]
		prolog += [s.setup()]
		if c.init in ("index", "offset"):
			prolog += ["vid.v v24"]
			if c.init == "offset" and s.sew > 8:
				prolog.append(f"vsll.vi v24,v24,{s.sew.bit_length()-4}")
	if c.prepare:
		prolog.append(c.prepare)
	body = [expand(c, arg, 0 if latency else i) for i in range(c.unroll)] if arg else []
	if c.init == "compact":
		body = [".option rvc", *body, ".option norvc"]
	return prolog + [".balign 64", "1:", *body, "addi a0,a0,-1", "bnez a0,1b",
		"csrr a0,vl" if s.sew else "li a0,0", "ret"]


def generate(out):
	features = "+v,+zba,+zbb,+zbc,+zbs,+zicond,+zfh,+zfa,+zvfh,+zvbb,+zvbc,+zvkned,+zvknhb,+zvksed,+zvksh,+zvkg"
	asm = [".text", ".option arch," + features, ".option norvc", ".option norelax"]
	decl, rows = [], []
	assert len({(c.name, c.shape, c.variant) for c in cases}) == len(cases)
	for n, c in enumerate(cases):
		for mode in (["tp", "lat"] if c.lat else ["tp"]):
			fn = f"k{n}_{mode}"
			decl.append(f"extern function {fn};")
			rows.append(f'\t{{ {fn}, {n}, "{mode}", "{c.ext}", {int(bool(c.shape.sew))} }},')
			asm += [".balign 64", f".global {fn}", f".type {fn},@function", f"{fn}:"]
			asm += ["\t" + line for line in kernel(c, mode == "lat")]
			asm += [f".size {fn},.-{fn}"]
	asm.append('.section .note.GNU-stack,"",@progbits')
	(out / "kernels.S").write_text("\n".join(asm) + "\n")
	(out / "kernels.h").write_text("\n".join([*decl, "static const struct job jobs[] = {", *rows, "};", ""]))
	print(f"{len(cases)} configurations, {len(rows)} loops")


def manifest():
	return json.dumps([asdict(c) for c in cases], sort_keys=True, ensure_ascii=False).encode()


if __name__ == "__main__":
	generate(Path(sys.argv[1]))
