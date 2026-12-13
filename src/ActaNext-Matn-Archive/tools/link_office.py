"""Small, assertion-checked overlay for a new Flow lab only; never touches the originals."""

from pathlib import Path
import shutil, sys

ROOT = Path(__file__).resolve().parents[1]
PATHS = [
    "domain/server.mjs",
    "app/Services/Office.php",
    "app/Services/Db.php",
    "routes/api.php",
    "app/Http/OfficeGateway.php",
    "public/router.php",
    "tools/lab.py",
    "web/common.js",
    "web/App.vue",
    "bin/seed.php",
    "bin/verify-tracking.php",
]


def link(home):
    src = ROOT / "module/office"
    for f in sorted(src.rglob("*")):
        if f.is_file():
            to = home / f.relative_to(src)
            to.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, to)

    def edit(p, a, b):
        dest = home / p
        s = dest.read_text("utf-8")
        assert s.count(a) == 1, (p, a, s.count(a))
        dest.write_text(s.replace(a, b), "utf-8")

    if not __debug__:
        raise RuntimeError("Do not disable anchor checks")
    # The first case is closed only after inserting its archival sample through regular commands.
    edit(
        "bin/seed.php",
        "if ($state === 'archive') {",
        "if ($state === 'archive' && !($o==='oran' && $idx===0)) {",
    )
    edit(
        "bin/verify-tracking.php",
        "!str_ends_with(getenv('AX_PG_DATABASE')?:'','_qa')",
        "(!str_ends_with(getenv('AX_PG_DATABASE')?:'','_qa')&&getenv('AX_PG_DATABASE')!=='actanext')",
    )
    edit(
        PATHS[0],
        "const handle = request => ",
        "import {service as scans} from '../../archive/core/ledger.mjs';\nconst handle = request => request.op==='archive' ? scans(request.archive) : ",
    )
    edit(PATHS[0], "detail: err.public ? err.detail : [],", "detail: err.public ? (err.detail||[]) : [],")
    p = PATHS[1]
    edit(p, "Studio, Tracking;", "Studio, Tracking, Archive;")
    edit(
        p,
        "'axRegister', 'axPublish', 'axWork',",
        "'axRegister', 'axPublish', 'axWork', 'arAdd','arEdit',",
    )
    edit(
        p,
        "'axBoard', 'axPeriod',",
        """'arAdd'=>['writer'],
            'arEdit'=>in_array($data['op']??'', ['hold','restore','return','approve','reopen'],true)?['reviewer']:['writer'],
            'arFind','arOpen','arBytes', 'axBoard', 'axPeriod',""",
    )
    edit(p, "['replace', 'bind', 'axRegister'", "['replace', 'bind', 'arEdit', 'axRegister'")
    edit(
        p,
        "$this->guardTrackingArchive($d,$a);",
        "$this->guardTrackingArchive($d,$a);$this->arcGuardClosing($id);",
    )
    edit(
        p,
        "'create' => $this->create($data),",
        """'arAdd'=>$this->arcAdd($d,$data),
            'arEdit'=>$this->arcChange($d,$args['paper'],$data,$tag),
            'create' => $this->create($data),""",
    )
    edit(
        p,
        "$media = new \\finfo(FILEINFO_MIME_TYPE)->buffer($bytes);",
        "ScanGate::check($bytes);\n                $media = new \\finfo(FILEINFO_MIME_TYPE)->buffer($bytes);",
    )
    edit(p, "'render' => 202,", "'render', 'arAdd' => 202,")
    edit(
        p,
        "case 'axCopy':",
        """case 'arFind':return $this->arcFind($data);
            case 'arOpen':case 'arBytes':return $this->arcRead($op,$args,$d);
            case 'axCopy':""",
    )
    edit(
        PATHS[2],
        "'FLOW_TAG' => 428,",
        "'ARC_TAG', 'FLOW_TAG' => 428,\n                            'ARC_STALE'=>412,\n                            'ARC_STATE','ARC_INTEGRITY','ARC_SEQUENCE'=>409,",
    )
    edit(
        PATHS[3],
        "$routes = [",
        """$routes = [
    ['POST','archive/search','arFind'],
    ['POST','dossiers/{dossier}/scans','arAdd'],
    ['GET','dossiers/{dossier}/scans/{paper}','arOpen'],
    ['GET','dossiers/{dossier}/scans/{paper}/original','arBytes'],
    ['POST','dossiers/{dossier}/scans/{paper}/events','arEdit'],""",
    )
    p = PATHS[4]
    edit(
        p,
        "$op === 'attach' ? 2950000 : 2200000",
        "$op==='arAdd'?5400000:($op === 'attach' ? 2950000 : 2200000)",
    )
    edit(p, "'moneyRegister', 'axPeriod'", "'moneyRegister', 'axPeriod', 'arFind'")
    edit(
        p,
        "if (in_array($op, ['axTracking'",
        "if(in_array($op,['arAdd','arOpen','arEdit'],true))$headers['ETag']=$value['tag'];\n            if (in_array($op, ['axTracking'",
    )
    edit(
        PATHS[5],
        "// Pre-built,",
        """if ($path === '/' || $path==='/archive' || $path==='/archive.js') {
    $script=$path==='/archive.js';
    $page=__DIR__.($script?'/archive.js':'/archive.html');
    if(!is_file($page)){http_response_code(503);exit;}
    header('Content-Type: '.($script?'text/javascript':'text/html').'; charset=UTF-8');
    header('Cache-Control: no-store');header('Referrer-Policy: no-referrer');header('X-Content-Type-Options: nosniff');
    header(\"Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; font-src data:; img-src data:; connect-src 'self'; frame-src 'none'; form-action 'none'; base-uri 'none'\");
    readfile($page);return true;
}
// Pre-built,""",
    )
    # The server edition serves Archive as the default, Flow at /office (its own CSP unchanged).
    edit(
        PATHS[5],
        "require __DIR__ . '/index.php';",
        "if($path==='/office')$_SERVER['REQUEST_URI']='/';\nrequire __DIR__ . '/index.php';",
    )
    p = PATHS[6]
    edit(
        p,
        'local["PHP_CLI_SERVER_WORKERS"] = "2"',
        'if args.mode=="demo":local["PHP_CLI_SERVER_WORKERS"] = "2"',
    )
    edit(
        p,
        'run("createdb", "-T", "template0", db)',
        'if args.mode in ("protect","reindex"):sys.exit("No existing lab. Start the demo or run check first.")\n        run("createdb", "-T", "template0", db)',
    )
    edit(
        p,
        "Assemble a fresh workspace from the Flow release first.",
        "Assemble the Archive training kit first.",
    )
    edit(
        p,
        'require("node", "php")\nif (',
        'require("node", "php", "timeout", "python3")\nif (not Path("public/archive.html").is_file() or not Path("../archive/node_modules/tesseract.js-core/tesseract-core-simd-lstm.wasm").is_file() or not Path("public/archive.js").is_file()):sys.exit("Missing Archive client or OCR core. Run the installer.")\nif (',
    )
    edit(p, "default=8093", "default=8094")
    edit(
        p,
        'run("php", "bin/seed.php", settings=cfg)',
        'run("php", "bin/seed.php", settings=cfg)\n        run("php","bin/archive-seed.php",settings=cfg)',
    )
    edit(
        p,
        'with worker(cfg) as w, web("office",',
        'with worker(cfg) as w, process("ocr",["php","bin/scan.php"],runtime(cfg)) as scanner, web("office",',
    )
    edit(p, "(w, app, rules)", "(w, app, rules, scanner)")
    edit(p, '"expose_php=0",', '"expose_php=0", "-d", "memory_limit=224M",')
    edit(
        p,
        'if args.mode == "follow":\n                    exercise_tracking()',
        'if args.mode == "follow":\n                    exercise_archive()',
    )
    edit(
        p,
        'choices=["api", "server", "edge", "bridge"]',
        'choices=["api", "server", "edge", "bridge", "files", "chain"]',
    )
    edit(
        p,
        "def exercise_tracking():",
        (ROOT / "module/exercise.inc.py").read_text("utf-8") + "\n\ndef exercise_tracking():",
    )
    edit(
        p,
        "    return cfg\n",
        '    if args.mode!="reindex":run("php","bin/verify-archive.php",settings=cfg)\n    return cfg\n',
    )
    edit(
        p,
        'if args.mode == "check":\n                    return',
        'if args.mode == "check":\n                    return\n                if args.mode in ("protect","recover","reindex"):\n                    custody(cfg)\n                    return',
    )
    edit(
        p,
        'choices=("demo", "check", "follow")',
        'choices=("demo", "check", "follow", "protect", "recover", "reindex")',
    )
    edit(
        p,
        "args = parser.parse_args()",
        """parser.add_argument("--clamd-socket",type=Path,help="local ClamAV UNIX socket; private --lab-files only")
parser.add_argument("--vault",type=Path,help="local encrypted backup, protect or recover only")
args = parser.parse_args()
if bool(args.vault)!= (args.mode in ("protect","recover")) or (args.mode!="demo" and args.lab_files):sys.exit("Check --vault / --lab-files options")
if args.clamd_socket and not(args.lab_files and args.clamd_socket.is_absolute() and args.clamd_socket.is_socket() and args.mode=="demo"):sys.exit("Use a local absolute socket only with --lab-files in a private lab.")
if args.vault:args.vault=args.vault.absolute()""",
    )
    edit(
        p,
        "                with worker(cfg) as w, process",
        """                if args.clamd_socket:cfg["AX_SCAN_SOCKET"]=str(args.clamd_socket)
                if not args.lab_files and run("psql","-XAtq","-c","SELECT count(*) FROM (SELECT 1 FROM ax.evidence WHERE NOT sample UNION ALL SELECT 1 FROM ax.scan_docs WHERE meta->'source'->>'type' IN ('scan','evidence')) u",settings=cfg,capture=True)!="0":
                    sys.exit("Local files present. Open only on the private loopback with --lab-files.")
                with worker(cfg) as w, process""",
    )
    edit(
        p,
        '                cfg = setup("actanext", args.lab_files)',
        '                if args.mode=="recover":\n                    custody(scope("actanext"))\n                    return\n                cfg = setup("actanext", args.lab_files)',
    )
    p = PATHS[7]
    edit(
        p,
        "  FilingRecorded:",
        """  ArchiveEntry:['تحديث وثيقة الأرشيف','Archive','blue'],
  OcrCompleted:['قراءة مسح ضوئي','Archive','green'],
  OcrFailed:['تعذّرت قراءة وثيقة','Archive','orange'],
  FilingRecorded:""",
    )
    edit(
        PATHS[8],
        "function openSearch() {",
        """async function scanRoom(){
    if(s.switching||s.busy||s.loading||s.reauth||s.commandPending||s.wordBusy||tools.current||!(await s.safeToLeave()))return;
    const id=['file','intake'].includes(s.page)&&s.file?.id?s.file.id:'';
    location.assign('/archive'+(id?'#folder/'+encodeURIComponent(id):''));
}
function openSearch() {""",
    )
    edit(
        PATHS[8],
        '<button\n            class="navlink docs-center"',
        '''<button class="navlink scan-room" v-if="i===0&&!s.reader&&!s.portable" title="أرشيف الوثائق" @click="scanRoom" :disabled="!!s.busy||s.loading||s.switching||!!s.wordBusy">
            <I name="Archive" :size="20"/><span>أرشيف الوثائق</span>
          </button>
          <button
            class="navlink docs-center"''',
    )


if __name__ == "__main__":
    link(Path(sys.argv[1]))
