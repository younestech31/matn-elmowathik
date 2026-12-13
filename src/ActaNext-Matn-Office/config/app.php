<?php
return [
    'name' => 'ActaNext',
    'debug' => false,
    'env' => getenv('APP_ENV') ?: 'production',
    'timezone' => 'Africa/Algiers',
    'locale' => 'ar',
    'fallback_locale' => 'en',
    'url' => getenv('APP_URL') ?: 'https://office.invalid',
];
