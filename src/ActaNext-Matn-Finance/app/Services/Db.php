<?php
namespace App\Services;
use PDO;
class Db
{
    public PDO $pdo;
    public function __construct(bool $setup = false)
    {
        $host = getenv('AX_PG_SOCKET') ?: '127.0.0.1';
        $db = getenv('AX_PG_DATABASE') ?: 'actanext';
        $port = getenv('AX_PG_PORT') ?: '5432';
        $user = $setup ? (getenv('AX_ADMIN_USER') ?: 'postgres') : 'ax_limited';
        $password = getenv($setup ? 'AX_ADMIN_PASSWORD' : 'AX_PASSWORD') ?: null;
        $this->pdo = new PDO("pgsql:host=$host;port=$port;dbname=$db", $user, $password, [
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            PDO::ATTR_EMULATE_PREPARES => false,
            PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        ]);
        $this->pdo->exec(
            "SET search_path=ax,pg_catalog; SET TIME ZONE 'UTC'; SET statement_timeout = '7s'; SET lock_timeout = '4s'; SET idle_in_transaction_session_timeout='15s'",
        );
    }
    public function q(string $sql, array $v = []): \PDOStatement
    {
        $s = $this->pdo->prepare($sql);
        $s->execute($v);
        return $s;
    }
    public function one(string $sql, array $v = []): ?array
    {
        return $this->q($sql, $v)->fetch() ?: null;
    }
    public function all(string $sql, array $v = []): array
    {
        return $this->q($sql, $v)->fetchAll();
    }
    public function val(string $sql, array $v = []): mixed
    {
        return $this->q($sql, $v)->fetchColumn();
    }
    public function tenant(string $office): void
    {
        $this->val("SELECT set_config('ax.office',?,true)", [$office]);
    }
    public function tx(callable $fn)
    {
        $this->pdo->beginTransaction();
        try {
            $result = $fn();
            $this->pdo->commit();
            return $result;
        } catch (\Throwable $e) {
            if ($this->pdo->inTransaction()) {
                $this->pdo->rollBack();
            }
            throw $e;
        }
    }
    public static function id(string $t): string
    {
        return $t . '_' . bin2hex(random_bytes(12));
    }
    public static function js(mixed $data): string
    {
        return json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    }
    public static function arr(string $s): array
    {
        return json_decode($s, true, 64, JSON_THROW_ON_ERROR);
    }
    public static function rules(string $op, array $data = []): array
    {
        $socket = getenv('AX_RULES_SOCKET') ?: dirname(__DIR__, 2) . '/storage/rules.sock';
        $pipe = @stream_socket_client('unix://' . $socket, $n, $m, 2);
        if ($pipe) {
            stream_set_timeout($pipe, 6);
            $wire = self::js(['op' => $op] + $data) . "\n";
            $pos = 0;
            while ($pos < strlen($wire) && ($sent = fwrite($pipe, substr($wire, $pos)))) {
                $pos += $sent;
            }
            $line = fgets($pipe, 16000000);
            fclose($pipe);
            if ($line) {
                $answer = self::arr($line);
                if (!$answer['ok']) {
                    throw new Problem(
                        match ($answer['code']) {
                            'STUDIO_STALE',
                            'STUDIO_STATE',
                            'MONEY_STATE',
                            'STALE_PIN',
                            'OVERPAY',
                            'DUPLICATE_INSTRUMENT',
                            'LEDGER_MISMATCH'
                                => 409,
                            'DENIED' => 403,
                            default => 422,
                        },
                        $answer['code'],
                        $answer['message'],
                        $answer['detail'],
                    );
                }
                return $answer['result'];
            }
        }
        throw new Problem(503, 'RULES_OFFLINE', 'خدمة التحقق غير متاحة مؤقتًا. لم يُحفظ التعديل.');
    }
}
