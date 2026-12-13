<?php
namespace App\Services;
class Problem extends \RuntimeException
{
    public function __construct(
        public int $status,
        public string $reason,
        string $message,
        public array $fields = [],
    ) {
        parent::__construct($message);
    }
    public static function require(
        bool $condition,
        string $message = 'تحقق من البيانات المدخلة.',
        string $code = 'INVALID',
        int $status = 422,
    ): void {
        if (!$condition) {
            throw new self($status, $code, $message);
        }
    }
    public static function found(mixed $row): mixed
    {
        if (!$row) {
            throw new self(404, 'NOT_FOUND', 'الملف غير موجود أو غير متاح لحسابك.');
        }
        return $row;
    }
}
