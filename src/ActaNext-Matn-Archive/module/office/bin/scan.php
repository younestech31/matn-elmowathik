<?php
// Leases serialize commit, NOT OCR; crash recovery uses the attempt number as a fence.
use App\Services\{Db, Office};
if (PHP_SAPI !== 'cli' || getenv('AX_DEMO') !== '1') {
    exit(2);
}
require dirname(__DIR__) . '/vendor/autoload.php';
umask(0077);
$db = new Db();
$once = in_array('--once', $argv, true);
function processImage(string $raw, array $cfg, ?array &$out): string
{
    $dir = dirname(__DIR__) . '/storage/' . Db::id('scan');
    if (!mkdir($dir, 0700)) {
        throw new RuntimeException('scan');
    }
    try {
        $src = $dir . '/source';
        $dest = $dir . '/answer.json';
        if (file_put_contents($src, $raw) !== strlen($raw)) {
            return 'ARC_FAILED';
        }
        $command = [
            'timeout',
            '-k',
            '3',
            '60',
            'node',
            '--max-old-space-size=96',
            '--max-semi-space-size=2',
            '--v8-pool-size=1',
            '--liftoff-only',
            '--no-wasm-tier-up',
            realpath(dirname(__DIR__, 2) . '/archive/tools/recognize.mjs'),
            $src,
            Db::js($cfg),
            $dest,
        ];
        $p = proc_open(
            $command,
            [['file', '/dev/null', 'r'], ['file', '/dev/null', 'w'], ['pipe', 'w']],
            $pipes,
            $dir,
            [
                'TMPDIR' => $dir,
                'PATH' => getenv('PATH'),
                'PYTHONPATH' => getenv('PYTHONPATH') ?: '',
                'LANG' => 'C.UTF-8',
                'OPENBLAS_NUM_THREADS' => '1',
            ],
        );
        if (!is_resource($p)) {
            return 'ARC_FAILED';
        }
        $err = trim(stream_get_contents($pipes[2], 6000));
        fclose($pipes[2]);
        $status = proc_close($p);
        if (in_array($status, [124, 137, 143])) {
            return 'ARC_TIMEOUT';
        }
        if ($status !== 0) {
            return preg_match(
                '/^STOP: (ARC_(?:ENGINE|DECODE|PAGES|DENSE|PROTECTED|MODEL|MEMORY|PIXELS|TYPE))$/D',
                $err,
                $m,
            )
                ? $m[1]
                : 'ARC_DECODE';
        }
        if (!is_file($dest) || filesize($dest) > 7600000) {
            return 'ARC_DENSE';
        }
        $out = Db::arr(file_get_contents($dest));
        return '';
    } finally {
        // This private directory and children are ours. Do not follow links.
        $it = new RecursiveIteratorIterator(
            new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS),
            RecursiveIteratorIterator::CHILD_FIRST,
        );
        foreach ($it as $f) {
            if ($f->isDir() && !$f->isLink()) {
                rmdir($f->getPathname());
            } else {
                unlink($f->getPathname());
            }
        }
        rmdir($dir);
    }
}
$offices = array_column($db->all('SELECT DISTINCT office_id FROM ax_auth.identities ORDER BY 1'), 'office_id');
do {
    try {
        $busy = false;
        foreach ($offices as $o) {
            $j = $db->tx(function () use ($db, $o) {
                $db->tenant($o);
                $x = $db->one(
                    "SELECT j.*,d.dossier_id,d.raw_sha,d.meta,s.body FROM scan_jobs j JOIN scan_docs d USING(office_id,paper_id) JOIN scan_log s USING(office_id,paper_id,seq) WHERE j.phase='waiting' OR (j.phase='running' AND j.started < now()-interval '85 seconds') ORDER BY j.ticket LIMIT 1 FOR UPDATE OF j SKIP LOCKED",
                );
                if (!$x) {
                    return null;
                }
                $x['exhausted'] = $x['attempts'] === 3;
                $lease = $db->one(
                    "UPDATE scan_jobs SET phase='running',attempts=least(3,attempts+1),started=clock_timestamp() WHERE paper_id=? AND seq=? RETURNING attempts,started",
                    [$x['paper_id'], $x['seq']],
                );
                $x = array_replace($x, $lease);
                if (
                    !$x['exhausted'] &&
                    $db->val(
                        'SELECT true FROM assignments f JOIN members m USING(office_id,member_id) WHERE f.dossier_id=? AND f.member_id=? AND m.enabled',
                        [$x['dossier_id'], $x['member_id']],
                    )
                ) {
                    $src = Db::arr($x['meta'])['source'];
                    if (
                        $src['type'] !== 'evidence' ||
                        (getenv('AX_ALLOW_FILES') === '1' &&
                            $db->val('SELECT true FROM active_evidence WHERE dossier_id=? AND evidence_id=?', [
                                $x['dossier_id'],
                                $src['key'],
                            ]))
                    ) {
                        $x['bytes'] = base64_decode(
                            $db->val("SELECT encode(contents,'base64') FROM scan_docs WHERE paper_id=?", [
                                $x['paper_id'],
                            ]),
                            true,
                        );
                    }
                }
                return $x;
            });
            if (!$j) {
                continue;
            }
            $busy = true;
            $out = null;
            if ($j['exhausted']) {
                $error = 'ARC_INTERRUPTED';
            } elseif (!isset($j['bytes'])) {
                $error = 'ARC_DENIED';
            } elseif (hash('sha256', $j['bytes']) !== $j['raw_sha']) {
                $error = 'ARC_INTEGRITY';
            } else {
                $error = processImage($j['bytes'], Db::arr($j['body'])['data']['settings'], $out);
            }
            // An expired third attempt becomes a failure; a late third result cannot win.
            $db->tx(function () use ($db, $o, $j, $out, $error) {
                $db->tenant($o);
                $app = new Office($db, ['office' => $o, 'id' => $j['member_id'], 'duty' => 'writer']);
                $app->arcFinish($j, $out, $error);
            });
            unset($j, $out);
        }
        if (!$busy && !$once) {
            usleep(680000);
        }
    } catch (Throwable $ex) {
        fwrite(
            STDERR,
            'Archive worker: ' . get_class($ex) . ' ' . basename($ex->getFile()) . ':' . $ex->getLine() . "\n",
        );
        if ($once) {
            throw $ex;
        }
        sleep(2);
    }
} while (!$once);
