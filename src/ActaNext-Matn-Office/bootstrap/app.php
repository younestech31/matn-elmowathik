<?php
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\{Middleware, Exceptions};
use Illuminate\Support\Facades\Route;
use Symfony\Component\HttpKernel\Exception\HttpExceptionInterface;
return Application::configure(basePath: dirname(__DIR__))
    ->withRouting(
        using: function () {
            Route::prefix('api/v1')->middleware('api')->group(base_path('routes/api.php'));
            Route::get('/', function () {
                return response(file_get_contents(public_path('desk/index.html')), 200, [
                    'Content-Type' => 'text/html; charset=UTF-8',
                    'Cache-Control' => 'no-cache',
                    'X-Content-Type-Options' => 'nosniff',
                    'Referrer-Policy' => 'no-referrer',
                    'Content-Security-Policy' =>
                        "default-src 'self'; script-src 'self'; connect-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; object-src 'none'; form-action 'self'; base-uri 'none'",
                ]);
            });
        },
    )
    ->withMiddleware(function (Middleware $m) {
        $m->use([\Illuminate\Http\Middleware\ValidatePostSize::class]);
        $m->group('api', []);
    })
    ->withExceptions(function (Exceptions $e) {
        $e->render(function (Throwable $x) {
            $status = $x instanceof HttpExceptionInterface ? $x->getStatusCode() : 500;
            return response()->json(
                [
                    'code' => 'HTTP_' . $status,
                    'message' => $status === 404 ? 'المورد غير موجود.' : 'تعذّر إتمام الطلب. حاول مجددًا.',
                ],
                $status,
                ['Cache-Control' => 'no-store'],
            );
        });
    })
    ->create();
