<?php
/** Checks under the caller's repeatable, read-only tenant transaction. */
use App\Services\{Db, Money};
function verifyMoney(Db $db, string $o, array &$stats, array &$leaves): void
{
    $catalog = Money::catalog($db);
    $seed = Money::run([
        'mode' => 'catalog',
        'rules' => Db::arr(file_get_contents(dirname(__DIR__) . '/fixtures/tariffs.json')),
    ])['catalog'];
    $byId = fn($x) => array_column($x, 'sha');
    $installed = $byId($catalog);
    $fixture = $byId($seed);
    sort($installed);
    sort($fixture);
    ensure($installed === $fixture, 'installed rule set');
    foreach ($catalog as $r) {
        $leaves[] = $r['sha'];
        $stats['rules']++;
    }
    $reports = Money::summaries($db, null);
    $counts = ['quotes' => 0, 'postings' => 0, 'payments' => 0, 'payment_events' => 0, 'money_journal' => 0];
    $group = [];
    $events = $db->all("SELECT j.*,a.dossier_id,d.type_version_id,d.intake_ref,
         e.details,e.actor_id AS who,e.aggregate_id,e.action,r.actor_id AS receipt_actor,r.safe_response->'entry'=j.payload AS exact,
          (SELECT (b.details->'data'->>'revision')::integer FROM audit_events b WHERE b.aggregate_id=a.dossier_id AND b.serial_no<e.serial_no AND b.action IN ('ActCreated','VersionSaved','Restored') ORDER BY b.serial_no DESC LIMIT 1) AS live_revision
         FROM money_journal j JOIN acts a USING(office_id,act_id) JOIN dossiers d USING(office_id,dossier_id)
         JOIN audit_events e USING(office_id,event_id) JOIN receipts r USING(office_id,command_id) ORDER BY j.act_id,e.serial_no");
    ensure(
        count($events) ===
            $db->val("SELECT count(*) FROM audit_events WHERE details->'data'->>'movement' IS NOT NULL"),
        'money event coverage',
    );
    foreach ($events as $row) {
        $j = Db::arr($row['payload']);
        $e = Db::arr($row['details'])['data'];
        $id = $j['actId'];
        $x = $j['data'];
        $kind = $j['kind'];
        $counts['money_journal']++;
        ensure(
            $row['who'] === $j['by'] &&
                $row['receipt_actor'] === $j['by'] &&
                $row['exact'] &&
                $row['action'] === Money::AUDIT[$kind] &&
                $row['aggregate_id'] === $row['dossier_id'] &&
                $e['movement'] === $j['id'] &&
                $e['command'] === $j['command'] &&
                $e['sha'] === $j['sha'] &&
                $e['seq'] === $j['seq'],
            'movement linkage',
        );
        if (!isset($group[$id])) {
            $group[$id] = [
                'office' => $o,
                'actId' => $id,
                'typeId' => $row['type_version_id'],
                'ref' => $row['intake_ref'],
                'catalog' => $catalog,
                'entries' => [],
                'snapshots' => [],
            ];
        }
        $group[$id]['entries'][] = $j;
        if ($kind === 'quote') {
            $counts['quotes']++;
            $c = $x['calculation'];
            $r = $db->one(
                'SELECT q.*,array_to_json(q.missing) AS absent,v.cdm,v.ordinal FROM quotes q JOIN revisions v USING(office_id,act_id,revision_id,content_sha) WHERE q.quote_id=?',
                [$x['quoteId']],
            );
            ensure(
                $r &&
                    $row['live_revision'] === $r['ordinal'] &&
                    $r['quote_sha'] === $x['quoteSha'] &&
                    $r['revision_id'] === $c['revisionId'] &&
                    $r['content_sha'] === $c['contentSha256'] &&
                    $r['effective_date'] === $c['effectiveDate'] &&
                    $r['rules_id'] === $c['rulesId'] &&
                    Db::arr($r['absent']) === $c['missing'] &&
                    sortedValue(Db::arr($r['breakdown'])) === sortedValue($c['lines']),
                'quote projection',
            );
            foreach (
                [
                    'subtotal' => 'subtotalMinor',
                    'total' => 'totalMinor',
                    'basis' => 'basisMinor',
                    'office_amount' => 'officeMinor',
                    'third_amount' => 'thirdMinor',
                ]
                as $field => $key
            ) {
                ensure(($r[$field] === null ? null : (string) $r[$field]) === $c[$key], 'quote amounts');
            }
            $group[$id]['snapshots'][$r['revision_id']] = [
                'revisionId' => $r['revision_id'],
                'contentSha256' => $r['content_sha'],
                'ordinal' => $r['ordinal'],
                'doc' => Db::arr($r['cdm']),
            ];
        } elseif ($kind === 'post') {
            $counts['postings']++;
            $t = $db->one(
                'SELECT p.*,v.ordinal FROM postings p JOIN quotes q USING(office_id,act_id,quote_id) JOIN revisions v USING(office_id,act_id,revision_id) WHERE p.movement_id=?',
                [$j['id']],
            );
            ensure(
                $t &&
                    $row['live_revision'] === $t['ordinal'] &&
                    $t['quote_id'] === $x['quoteId'] &&
                    $t['posted_by'] === $j['by'] &&
                    (string) $t['total'] === $x['totalMinor'] &&
                    strtotime($t['posted_at']) === strtotime($j['at']),
                'posting projection',
            );
        } else {
            if ($kind === 'pay') {
                $counts['payments']++;
            }
            $counts['payment_events']++;
            $p = $db->one(
                'SELECT e.*,p.*,e.seq AS v FROM payment_events e JOIN payments p USING(office_id,payment_id) WHERE e.movement_id=?',
                [$j['id']],
            );
            ensure(
                $p &&
                    $p['payment_id'] === $x['paymentId'] &&
                    $p['quote_id'] === $x['quoteId'] &&
                    $p['method'] === $x['method'] &&
                    $p['instrument_key'] === $x['instrument'] &&
                    $p['due'] === $x['due'] &&
                    (string) $p['amount'] === $x['amountMinor'] &&
                    (string) $p['office_amount'] === $x['officeMinor'] &&
                    (string) $p['third_amount'] === $x['thirdMinor'],
                'payment allocation',
            );
            ensure(
                $p['v'] === $x['version'] &&
                    $p['action'] === $kind &&
                    $p['actor_id'] === $j['by'] &&
                    (string) $p['delta'] === $x['delta'] &&
                    $p['slip'] === $x['receiptNo'] &&
                    $p['against'] === $x['against'] &&
                    $p['reason'] === $x['reason'] &&
                    $p['evidence_ref'] === $x['evidence'] &&
                    strtotime($p['occurred_at']) === strtotime($j['at']),
                'payment history',
            );
            if ($p['state_version'] === $p['v']) {
                ensure($p['state'] === $x['state'], 'payment state');
            }
        }
        $leaves[] = $j['sha'];
    }
    foreach ($counts as $t => $n) {
        ensure($n === $db->val("SELECT count(*) FROM $t"), 'money coverage ' . $t);
        $stats[$t] += $n;
    }
    ensure(
        !$db->val(
            "SELECT true FROM payments p JOIN payment_events e USING(office_id,payment_id) GROUP BY p.office_id,p.payment_id HAVING max(seq)<>p.state_version OR sum(e.delta)<>(CASE WHEN p.state='cleared' THEN p.amount ELSE 0 END)",
        ),
        'net proceeds',
    );
    foreach ($group as $id => $ctx) {
        $ctx['snapshots'] = array_values($ctx['snapshots']);
        $replayed = Money::run(['mode' => 'verify'] + $ctx);
        $summary = $reports[$id];
        unset($summary['id'], $summary['actId']);
        sort($summary['cheques']);
        sort($replayed['summary']['cheques']);
        ensure(sortedValue($summary) === sortedValue($replayed['summary']), 'ledger roll-up');
        $leaves[] = hash('sha256', Db::js(sortedValue($summary)));
        $verifyPrint = function ($seq, $kind) use ($ctx, &$leaves, &$stats) {
            $file = Money::run(
                ['mode' => 'print', 'actor' => ['duty' => 'reviewer'], 'kind' => $kind, 'seq' => $seq] + $ctx,
            )['binary'];
            ensure(
                hash('sha256', base64_decode($file['data'], true)) === $file['sha'],
                'finance output digest',
            );
            $leaves[] = $file['sha'];
            $stats['moneyPrints']++;
        };
        if ($summary['posted']) {
            $verifyPrint($summary['seq'], 'card');
        }
        foreach ($ctx['entries'] as $item) {
            if (isset($item['data']['receiptNo'])) {
                $verifyPrint($item['seq'], 'receipt');
            }
        }
    }
}
