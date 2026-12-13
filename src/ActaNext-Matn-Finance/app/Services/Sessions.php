<?php
namespace App\Services;
class Sessions
{
    public function __construct(private Db $db) {}
    public static function demo(): bool
    {
        return getenv('AX_DEMO') === '1';
    }
    public function choices(): array
    {
        $items = self::demo()
            ? $this->db->all(
                'select login,office_id as office,display_name as name,duty from ax_auth.identities WHERE password_hash IS NULL order by office_id, login',
            )
            : [];
        return ['demo' => self::demo(), 'users' => $items];
    }
    public function login(array $data): array
    {
        $uid = strtolower(trim(is_string($data['login'] ?? null) ? $data['login'] : ''));
        $pwd = is_string($data['password'] ?? null) ? $data['password'] : '';
        Problem::require(strlen($uid) <= 100 && strlen($pwd) <= 300);
        $bucket = hash('sha256', $uid);
        $n = $this->db->val(
            "INSERT INTO ax_auth.throttle AS t VALUES (?,1,now()+interval '1 minute') ON CONFLICT(bucket) DO UPDATE SET count=case when t.until_at<now() then 1 else t.count+1 end, until_at=case when t.until_at<now() then now()+interval '1 minute' else t.until_at end RETURNING count",
            [$bucket],
        );
        Problem::require($n <= (self::demo() ? 180 : 10), 'طلبات دخول كثيرة. انتظر دقيقة.', 'THROTTLED', 429);
        $account = $this->db->one('SELECT * FROM ax_auth.identities WHERE login=?', [$uid]);
        $valid =
            $account &&
            ($account['password_hash'] !== null
                ? password_verify($pwd, $account['password_hash'])
                : self::demo());
        Problem::require($valid, 'تحقّق من اسم الدخول وكلمة المرور.', 'UNAUTHENTICATED', 401);
        return $this->db->tx(function () use ($account, $uid) {
            $this->active($account);
            $raw = bin2hex(random_bytes(32));
            $this->db->q('DELETE FROM ax_auth.sessions WHERE expires<now()');
            $this->db->q("INSERT INTO ax_auth.sessions VALUES(?,?,now()+interval '2 hours')", [
                hash('sha256', $raw),
                $uid,
            ]);
            return ['token' => $raw, 'login' => $uid, 'ttl' => 7200];
        });
    }
    private function active(array $r): array
    {
        $this->db->tenant($r['office_id']);
        $found = $this->db->one(
            'SELECT o.label FROM offices o JOIN members m USING(office_id) WHERE m.member_id=? AND m.enabled',
            [$r['member_id']],
        );
        Problem::require((bool) $found, 'الحساب غير مفعّل.', 'UNAUTHENTICATED', 401);
        return [
            'name' => $r['display_name'],
            'id' => $r['member_id'],
            'office' => $r['office_id'],
            'duty' => $r['duty'],
            'login' => $r['login'],
            'officeLabel' => $found['label'],
        ];
    }
    public function actor(string $token): array
    {
        $row = $this->db->one(
            'SELECT i.* FROM ax_auth.identities i INNER JOIN ax_auth.sessions s USING(login) WHERE s.secret_sha=? AND s.expires>now()',
            [hash('sha256', $token)],
        );
        Problem::require((bool) $row, 'انتهت الجلسة. سجّل الدخول للمتابعة.', 'UNAUTHENTICATED', 401);
        return $this->active($row);
    }
    public function logout(string $token): array
    {
        $this->db->q('DELETE FROM ax_auth.sessions WHERE secret_sha=?', [hash('sha256', $token)]);
        return ['ok' => true];
    }
}
