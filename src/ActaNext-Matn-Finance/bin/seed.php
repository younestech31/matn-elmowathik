<?php
/** Insert exactly two independent, synthetic training offices. Never connect to a live office. */
if (PHP_SAPI !== 'cli' || getenv('AX_DEMO') !== '1') {
    exit("Set AX_DEMO=1 for the isolated lab first.\n");
}
require dirname(__DIR__) . '/vendor/autoload.php';
use App\Services\{Db, Office, Money};
set_exception_handler(function (Throwable $e) {
    fwrite(STDERR, $e::class . ': ' . $e->getMessage() . "\n" . $e->getTraceAsString() . "\n");
    exit(1);
});
$db = new Db(true);
$meta = Db::rules('meta');
$data = Db::arr(file_get_contents(dirname(__DIR__) . '/fixtures/training.json'));
$db->tx(function () use ($db, $data, $meta) {
    if ($db->val('SELECT count(*) FROM offices')) {
        throw new RuntimeException('Use a fresh isolated database. No changes made.');
    }
    foreach ($data['offices'] as $o => $name) {
        $db->tenant($o);
        $db->q('INSERT INTO offices VALUES(?,?)', [$o, $name]);
        foreach ($data['people'] as $person) {
            [$m, $n, $d] = $person;
            $db->q('INSERT INTO members VALUES(?,?,true)', [$o, $m]);
            $db->q('INSERT INTO ax_auth.identities VALUES(?,?,?,?,?,NULL)', [
                $o . '.' . $m,
                $o,
                $m,
                $o === 'oran' ? $n : $data['alias'][$m],
                $d,
            ]);
        }
        $db->q("INSERT INTO type_versions VALUES(?,'sale.v1','sale',1,?)", [
            $o,
            Db::js(['required' => ['sellerId', 'buyerId', 'title'], 'scope' => 'training-only']),
        ]);
        $catalog = Money::run([
            'mode' => 'catalog',
            'rules' => Db::arr(file_get_contents(dirname(__DIR__) . '/fixtures/tariffs.json')),
        ])['catalog'];
        foreach ($catalog as $rule) {
            $v = $rule['spec'];
            $db->q('INSERT INTO rule_versions VALUES(?,?,?,?,?,?,?,?,?)', [
                $o,
                $v['id'],
                $v['reference'],
                $v['validFrom'],
                $v['validTo'],
                $rule['sha'],
                Db::js($v),
                $v['scheme'],
                $v['typeId'],
            ]);
        }
        $db->q("INSERT INTO layout_versions VALUES(?,'review.ar.v1','docx',?)", [$o, $meta['renderer']]);
        foreach ($meta['catalog'] as $i => $t) {
            $db->q("INSERT INTO template_versions VALUES(?,?,'sale.v1',?,?,?)", [
                $o,
                $t['template'],
                $t['id'],
                $t['version'],
                $meta['digests'][$i],
            ]);
            foreach (['parties', 'purpose', 'property', 'payment', 'delivery', 'review'] as $k => $uid) {
                $version = $t['template'] . '.' . $uid;
                $db->q('INSERT INTO clause_versions VALUES(?,?,?,?,?,?)', [
                    $o,
                    $version,
                    $t['template'],
                    $k + 1,
                    $uid === 'review' ? 'true' : 'false',
                    hash('sha256', $version . $meta['renderer']),
                ]);
            }
        }
        // A real, independently published training recipe makes the new workflow immediately usable.
        $start = new Office($db, ['id' => 'writer', 'office' => $o, 'duty' => 'writer']);
        $item = $start->invoke(
            'studioNew',
            [],
            ['action' => 'save', 'expected' => 0, 'recipe' => Db::rules('studioSample')['recipe']],
            '',
            Db::id('req'),
        );
        $item = $start->invoke(
            'studioChange',
            ['item' => $item['id']],
            ['action' => 'submit', 'expected' => $item['seq'], 'eventSha' => $item['eventSha']],
            '',
            Db::id('req'),
        );
        new Office($db, ['id' => 'reviewer', 'office' => $o, 'duty' => 'reviewer'])->invoke(
            'studioChange',
            ['item' => $item['id']],
            ['action' => 'publish', 'expected' => $item['seq'], 'eventSha' => $item['eventSha']],
            '',
            Db::id('req'),
        );
        $list = $data[$o === 'oran' ? 'fixtures' : 'other'];
        foreach (
            $list
            as $idx => [$seller, $buyer, $type, $address, $area, $price, $state, $count, $owner, $delay]
        ) {
            $clock = time() - $delay * 60 - 100;
            $call = function ($who, $op, $args = [], $body = [], $tag = '') use ($o, $db, &$clock) {
                $api = new Office(
                    $db,
                    ['id' => $who, 'office' => $o, 'duty' => $who === 'reviewer' ? 'reviewer' : 'writer'],
                    gmdate('c', $clock += 12),
                );
                return $api->invoke($op, $args, $body, $tag, Db::id('req'));
            };
            $t = array_values(array_filter($meta['catalog'], fn($v) => $v['id'] === $type))[0];
            $f = [
                'type' => $type,
                'sellers' => [['kind' => 'person', 'name' => $seller, 'share' => '1/1']],
                'buyer' => ['kind' => 'person', 'name' => $buyer],
                'area' => $area,
                'address' => $address,
                'price' => $price,
                'city' => mb_substr($name, 5),
                'delivery' => date('Y-m-d', $clock + 30 * 86400),
                'date' => date('Y-m-d', $clock),
                'titleNo' => 'SIM-' . (920 + $idx) . '/' . date('Y', $clock),
            ];
            if ($state === 'joint') {
                $f['sellers'] = [
                    ['kind' => 'person', 'name' => $seller, 'share' => '1/3'],
                    ['kind' => 'person', 'name' => $seller, 'share' => '2/3'],
                ];
            }
            $r = $call($owner, 'create', [], ['form' => $f]);
            $did = ['dossier' => $r['id']];
            $gen = 1;
            foreach (array_slice(['sellerId', 'buyerId', 'title'], 0, $count) as $kind) {
                $call($owner, 'attach', $did, ['key' => $kind, 'generation' => $gen++, 'sample' => true]);
            }
            if ($state === 'intake') {
                continue;
            }
            $h = $call($owner, 'open', $did, ['generation' => $gen, 'templateVersionId' => $t['template']]);
            $args = ['act' => $h['id']];
            if (in_array($state, ['review', 'approved', 'draft']) && $count === 3) {
                $h = $call(
                    $owner,
                    'bind',
                    $args,
                    ['entries' => [['key' => 'titleNo', 'value' => $f['titleNo'] . '-A']]],
                    $h['etag'],
                );
            }
            if (!in_array($state, ['draft', 'joint'])) {
                $pin = ['revisionId' => $h['revisionId'], 'contentSha256' => $h['contentSha256']];
                $call(
                    $owner,
                    'review',
                    $args,
                    $pin + ['action' => 'submit', 'expectedStateVersion' => $h['stateVersion']],
                );
                if ($state === 'review') {
                    $call(
                        $owner,
                        'comment',
                        $args,
                        $pin + [
                            'clauseId' => 'property',
                            'body' => 'يرجى مطابقة وصف العقار ومرجع السند مع الوثيقة المرفقة.',
                        ],
                    );
                } else {
                    $call(
                        'reviewer',
                        'review',
                        $args,
                        $pin + [
                            'action' => $state === 'returned' ? 'return' : 'approve',
                            'reason' => 'يرجى تدقيق حدود القطعة وإضافة تفاصيل الجهة الغربية.',
                            'expectedStateVersion' => $h['stateVersion'] + 1,
                        ],
                    );
                }
            }
            if ($o === 'oran') {
                foreach ($data['money'] as $entry) {
                    if ($entry['file'] !== $idx + 1) {
                        continue;
                    }
                    $anchor = ['revisionId' => $h['revisionId'], 'contentSha256' => $h['contentSha256']];
                    $q = $call($owner, 'moneyQuote', $args, $anchor + ['scheme' => 'lab', 'units' => 1])[
                        'entry'
                    ];
                    if (!$entry['post']) {
                        continue;
                    }
                    $pin = ['quoteId' => $q['data']['quoteId'], 'quoteSha' => $q['data']['quoteSha']];
                    $last = $call(
                        $owner,
                        'moneyPost',
                        $args,
                        $anchor + $pin + ['confirmTraining' => true, 'expectedSeq' => 1],
                    )['entry'];
                    foreach ($entry['payments'] as $pay) {
                        if (($pay['amountMinor'] ?? '') === 'all') {
                            $pay['amountMinor'] = $q['data']['calculation']['totalMinor'];
                        }
                        if (isset($pay['days'])) {
                            $pay['due'] = new DateTimeImmutable('@' . (time() + $pay['days'] * 86400))
                                ->setTimezone(new DateTimeZone('Africa/Algiers'))
                                ->format('Y-m-d');
                            unset($pay['days']);
                        }
                        $reject = $pay['reject'] ?? false;
                        unset($pay['reject']);
                        $last = $call(
                            $owner,
                            'moneyPay',
                            $args,
                            $pin + $pay + ['expectedSeq' => $last['seq']],
                        )['entry'];
                        if ($reject) {
                            $last = $call(
                                $owner,
                                'moneyChange',
                                $args + ['payment' => $last['data']['paymentId']],
                                $pin + [
                                    'action' => 'reject',
                                    'version' => 1,
                                    'reason' => 'رفض تدريبي من البنك',
                                    'evidence' => 'QA-RET-07',
                                    'expectedSeq' => $last['seq'],
                                ],
                            )['entry'];
                        }
                    }
                }
            }
            if ($state === 'archive') {
                $call($owner, 'archive', $did, ['generation' => $gen + 1, 'archived' => true]);
            }
        }
    }
});
echo "Seeded two fictional workspaces.\n";
