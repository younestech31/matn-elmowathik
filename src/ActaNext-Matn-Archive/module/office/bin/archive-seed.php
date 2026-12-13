<?php
// Pre-recorded fixture transitions, not approvals by real people. The benchmark labels
// are never used in the live OCR subprocess. Only run for a freshly installed lab.
use App\Services\{Db, Office};
if (PHP_SAPI !== 'cli' || getenv('AX_DEMO') !== '1') {
    exit(2);
}
require dirname(__DIR__) . '/vendor/autoload.php';
$path = dirname(__DIR__, 2) . '/archive/';
$initial = Db::arr(gzdecode(file_get_contents($path . 'support/initial.json.gz')));
$cases = Db::arr(file_get_contents($path . 'samples/ink/index.json'));
$db = new Db();
$db->tx(function () use ($db, $initial, $cases) {
    foreach (['oran', 'tlemcen'] as $t) {
        $db->tenant($t);
        if ($db->val('SELECT count(*) FROM scan_docs')) {
            throw new RuntimeException('Not empty');
        }
    }
    foreach (array_reverse($cases) as $c) {
        if (!$c['initial']) {
            continue;
        }
        $sample = $initial[$c['key']];
        $o = $c['office'];
        $db->tenant($o);
        $d = $db->val('SELECT dossier_id FROM dossiers ORDER BY intake_ref LIMIT 1 OFFSET ?', [$c['slot'] - 1]);
        $app = fn($a) => new Office($db, ['id' => $a, 'office' => $o, 'duty' => $a]);
        $fields = [
            'from' => 'sample',
            'source' => $c['key'],
            'title' => $c['title'],
            'kind' => $c['kind'],
            'settings' => ['lang' => $c['lang'], 'layout' => 'auto', 'turn' => 0, 'deskew' => true],
        ];
        $add = $app('writer')->invoke('arAdd', ['dossier' => $d], $fields, '', Db::id('fixture'));
        $id = $add['id'];
        $args = ['dossier' => $d, 'paper' => $id];
        $db->q("UPDATE scan_jobs SET phase='running',started=clock_timestamp(),attempts=1 WHERE paper_id=?", [
            $id,
        ]);
        $app('writer')->arcFinish(['dossier_id' => $d, 'paper_id' => $id, 'seq' => 1, 'attempts' => 1], $sample);
        if ($sample['submitted']) {
            $tag = $db->val("SELECT card->>'tag' FROM scan_index WHERE paper_id=?", [$id]);
            $ack = $app('writer')->invoke(
                'arEdit',
                $args,
                ['op' => 'submit', 'data' => ['pages' => $sample['submitted'], 'checked' => true]],
                $tag,
                Db::id('fixture'),
            );
            if ($c['initial'] !== 'review') {
                $app('reviewer')->invoke(
                    'arEdit',
                    $args,
                    $c['initial'] === 'approved'
                        ? ['op' => 'approve', 'data' => ['checked' => true]]
                        : [
                            'op' => 'return',
                            'data' => ['reason' => 'راجع اسم البلدية وتاريخ التحقق مقابل صورة التسليم.'],
                        ],
                    $ack['tag'],
                    Db::id('fixture'),
                );
            }
        }
        if ($o === 'oran' && $c['slot'] === 1) {
            $row = $db->one('SELECT owner_id,generation FROM dossiers WHERE dossier_id=?', [$d]);
            $writer = new Office($db, ['office' => $o, 'id' => $row['owner_id'], 'duty' => 'writer']);
            $writer->invoke(
                'archive',
                ['dossier' => $d],
                ['generation' => $row['generation'], 'archived' => true],
                '',
                Db::id('fixture'),
            );
        }
        if ($db->val("SELECT card->>'state' FROM scan_index WHERE paper_id=?", [$id]) !== $c['initial']) {
            throw new RuntimeException('Missing state');
        }
    }
});
echo "Six artificial entries · AXR/1\n";
