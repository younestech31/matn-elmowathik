<?php
namespace App\Services;
use App\Services\Problem as P;

/** Reads use the same transaction snapshot as the file ACL. Command authorization,
 * dossier lock, actor/key serialization and replay live in Office::invoke. */
final class Money
{
    public const AUDIT = [
        'quote' => 'FeesCalculated',
        'post' => 'FeesPosted',
        'pay' => 'PaymentLogged',
        'settle' => 'PaymentSettled',
        'reject' => 'PaymentRejected',
        'reverse' => 'PaymentReversed',
    ];
    public static function run(array $cash): array
    {
        return Db::rules('finance', ['cash' => $cash]);
    }
    public static function catalog(Db $db): array
    {
        return array_map(
            fn($r) => ['spec' => Db::arr($r['spec']), 'sha' => $r['rule_sha']],
            $db->all('SELECT rule_sha,spec FROM rule_versions ORDER BY rules_id'),
        );
    }
    public static function journal(Db $db, string $act): array
    {
        return array_map(
            fn($r) => Db::arr($r['payload']),
            $db->all('SELECT payload FROM money_journal WHERE act_id=? ORDER BY seq', [$act]),
        );
    }
    /** Only cleared and reversed events enter cash-flow reporting. Dates are inclusive in Algeria. */
    public static function register(Db $db, array $actor, array $input): array
    {
        $query = self::run(['mode' => 'period', 'body' => $input]);
        $params = [$actor['id'], $query['from'], $query['to']];
        $extra = '';
        if ($query['method'] !== 'all') {
            $extra = ' AND p.method=?';
            $params[] = $query['method'];
        }
        $entries = $db->all(
            "SELECT d.dossier_id,j.payload FROM payment_events e JOIN money_journal j USING(office_id,movement_id)
          JOIN payments p USING(office_id,payment_id) JOIN acts a USING(office_id,act_id) JOIN dossiers d USING(office_id,dossier_id)
          JOIN assignments t USING(office_id,dossier_id) WHERE t.member_id=? AND e.delta<>0
          AND e.occurred_at>= (?::date::timestamp AT TIME ZONE 'Africa/Algiers') AND e.occurred_at< ((?::date+1)::timestamp AT TIME ZONE 'Africa/Algiers')" .
                $extra .
                ' LIMIT 2001',
            $params,
        );
        P::require(
            count($entries) <= 2000,
            'الفترة تتضمن أكثر من 2000 تسوية. اختر فترة أقصر.',
            'PERIOD_LIMIT',
        );
        return self::run([
            'mode' => 'register',
            'actor' => ['duty' => $actor['duty']],
            'office' => $actor['office'],
            'body' => $query,
            'entries' => array_map(
                fn($r) => ['dossier' => $r['dossier_id'], 'entry' => Db::arr($r['payload'])],
                $entries,
            ),
        ]);
    }
    public static function reminders(Db $db, string $actor): array
    {
        return $db->all(
            "SELECT a.dossier_id AS id,d.intake_ref AS ref,p.due FROM payments p JOIN postings t USING(office_id,quote_id)
         JOIN acts a USING(office_id,act_id) JOIN dossiers d USING(office_id,dossier_id) JOIN assignments s USING(office_id,dossier_id)
         WHERE s.member_id=? AND NOT d.archived AND p.method='cheque' AND p.state='pending' AND p.due<=((now() AT TIME ZONE 'Africa/Algiers')::date+7)
         ORDER BY p.due,a.dossier_id,p.payment_id LIMIT 10",
            [$actor],
        );
    }
    public static function posted(Db $db, string $act): bool
    {
        return (bool) $db->val('SELECT true FROM postings WHERE act_id=?', [$act]);
    }
    public static function guardBasis(Db $db, array $act, array $next): void
    {
        $old = array_column($act['doc']['fields'], 'value', 'id');
        $new = array_column($next['fields'], 'value', 'id');
        if ($old['price'] !== $new['price'] || $old['date'] !== $new['date']) {
            P::require(
                !self::posted($db, $act['act_id']),
                'الثمن وتاريخ التحرير مثبتان بقيد مالي. لا يمكن تعديلهما أو استعادتهما إلى قيمة أخرى.',
                'POSTED_BASIS',
                409,
            );
        }
    }
    public static function guardArchive(Db $db, ?array $act): void
    {
        if (!$act) {
            return;
        }
        $open = $db->val(
            "SELECT true FROM postings t WHERE t.act_id=? AND t.total > (SELECT COALESCE(sum(amount),0) FROM payments p WHERE p.quote_id=t.quote_id AND p.state='cleared')",
            [$act['act_id']],
        );
        P::require(!$open, 'لا يمكن أرشفة الملف وفي البطاقة رصيد مفتوح.', 'OPEN_BALANCE', 409);
    }
    /** Read the constrained SQL projections, independently of the event replayer. */
    public static function summaries(Db $db, ?string $member): array
    {
        $rows = $db->all(
            "SELECT a.dossier_id,a.act_id,t.quote_id,q.office_amount,q.third_amount,
         z.last_seq,z.quotes,p.method,p.state,p.instrument_key,p.office_amount AS allocation,p.third_amount AS deposit,p.due
         FROM acts a JOIN (SELECT act_id,max(seq) AS last_seq,count(*) FILTER(WHERE kind='quote') AS quotes FROM money_journal GROUP BY act_id) z USING(act_id)
         LEFT JOIN postings t USING(office_id,act_id) LEFT JOIN quotes q USING(office_id,act_id,quote_id)
         LEFT JOIN payments p USING(office_id,quote_id) " .
                ($member !== null
                    ? 'WHERE EXISTS (SELECT 1 FROM assignments s WHERE s.member_id=? AND s.dossier_id=a.dossier_id)'
                    : '') .
                ' ORDER BY a.act_id, p.payment_id',
            $member !== null ? [$member] : [],
        );
        $result = [];
        foreach ($rows as $row) {
            $act = $row['act_id'];
            if (!isset($result[$act])) {
                $o = $row['office_amount'] ?? 0;
                $t = $row['third_amount'] ?? 0;
                $start = fn($n) => [
                    'total' => (string) $n,
                    'paid' => '0',
                    'pending' => '0',
                    'outstanding' => (string) $n,
                    'available' => (string) $n,
                ];
                $result[$act] = [
                    'id' => $row['dossier_id'],
                    'actId' => $act,
                    'seq' => $row['last_seq'],
                    'quotes' => $row['quotes'],
                    'posted' => $row['quote_id'] !== null,
                    'amounts' => $start($o + $t),
                    'office' => $start($o),
                    'third' => $start($t),
                    'pending' => 0,
                    'cheques' => [],
                    'rejected' => 0,
                ];
            }
            $r = &$result[$act];
            $state = $row['state'];
            if ($state === 'rejected') {
                $r['rejected']++;
            }
            if ($state === 'pending') {
                $r['pending']++;
                if ($row['method'] === 'cheque') {
                    $r['cheques'][] = [
                        'due' => $row['due'],
                        'amountMinor' => (string) ($row['allocation'] + $row['deposit']),
                        'instrument' => $row['instrument_key'],
                    ];
                }
            }
            if (!in_array($state, ['pending', 'cleared'], true)) {
                continue;
            }
            foreach (
                [
                    'amounts' => $row['allocation'] + $row['deposit'],
                    'office' => $row['allocation'],
                    'third' => $row['deposit'],
                ]
                as $kind => $value
            ) {
                $x = &$r[$kind];
                $bucket = $state === 'cleared' ? 'paid' : 'pending';
                $x[$bucket] = (string) ((int) $x[$bucket] + $value);
                $x['outstanding'] = (string) ((int) $x['total'] - (int) $x['paid']);
                $x['available'] = (string) ((int) $x['outstanding'] - (int) $x['pending']);
            }
            unset($r, $x);
        }
        return $result;
    }
    public static function execute(
        Office $app,
        string $op,
        array $args,
        array $body,
        array $d,
        array $head,
        array $doc,
    ): array {
        $db = $app->db;
        $actor = ['id' => $app->m, 'duty' => $app->role];
        $id = $head['id'];
        $ctx = [
            'office' => $app->o,
            'actor' => $actor,
            'typeId' => $d['type_version_id'],
            'actId' => $id,
            'ref' => $d['intake_ref'],
            'head' => $head,
            'entries' => self::journal($db, $id),
            'catalog' => self::catalog($db),
        ];
        if ($op === 'moneyExport') {
            return self::run($ctx + ['mode' => 'export']);
        }
        if ($op === 'moneyBook') {
            return self::run($ctx + ['mode' => 'read']);
        }
        if ($op === 'moneyPrint') {
            P::require(
                (bool) preg_match('/^[1-9]\d{0,4}$/D', $args['seq']) &&
                    in_array($args['format'], ['view', 'docx'], true),
            );
            return self::run(
                $ctx + [
                    'mode' => 'print',
                    'kind' => $args['kind'],
                    'seq' => (int) $args['seq'],
                    'format' => $args['format'],
                ],
            );
        }
        $kind = match ($op) {
            'moneyQuote' => 'quote',
            'moneyPost' => 'post',
            'moneyPay' => 'pay',
            'moneyChange' => $body['action'] ?? '',
        };
        if ($op === 'moneyChange') {
            P::require(
                in_array($kind, ['settle', 'reject', 'reverse'], true) &&
                    !array_key_exists('paymentId', $body),
            );
            unset($body['action']);
            $body['paymentId'] = $args['payment'];
        }
        $entry = self::run(
            $ctx + [
                'mode' => 'write',
                'kind' => $kind,
                'id' => Db::id('m'),
                'at' => $app->seedTime ?: gmdate('c'),
                'command' => $app->commandId(),
                'body' => $body,
                'doc' => $doc,
            ],
        )['entry'];
        $event = $app->event($d['dossier_id'], self::AUDIT[$kind], [
            'movement' => $entry['id'],
            'seq' => $entry['seq'],
            'sha' => $entry['sha'],
        ]);
        try {
            $db->q(
                'INSERT INTO money_journal(office_id,act_id,seq,movement_id,actor_id,command_id,event_id,kind,event_sha,payload,recorded_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                [
                    $app->o,
                    $id,
                    $entry['seq'],
                    $entry['id'],
                    $app->m,
                    $app->commandId(),
                    $event,
                    $kind,
                    $entry['sha'],
                    Db::js($entry),
                    $entry['at'],
                ],
            );
        } catch (\PDOException $ex) {
            if ($ex->getCode() === '23505' && $kind === 'pay' && $entry['data']['method'] !== 'cash') {
                throw new P(409, 'DUPLICATE_INSTRUMENT', 'سبق تسجيل هذه الأداة في المكتب.');
            }
            throw $ex;
        }
        return ['entry' => $entry];
    }
}
