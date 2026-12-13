<?php
use Illuminate\Support\Facades\Route;
use App\Http\OfficeGateway;
$routes = [
    ['GET', 'session', 'session'],
    ['POST', 'session', 'login'],
    ['DELETE', 'session', 'logout'],
    ['GET', 'workspace', 'workspace'],
    ['GET', 'studio', 'studio'],
    ['POST', 'studio/items', 'studioNew'],
    ['POST', 'studio/items/{item}/changes', 'studioChange'],
    ['POST', 'acts/{act}/library-clauses', 'insertLibrary'],
    ['POST', 'acts/{act}/mandates', 'checkMandate'],
    ['GET', 'act-types', 'types'],
    ['GET', 'act-types/{typeId}/templates', 'templates'],
    ['POST', 'dossiers', 'create'],
    ['GET', 'dossiers/{dossier}', 'file'],
    ['PUT', 'dossiers/{dossier}/intake', 'intake'],
    ['POST', 'dossiers/{dossier}/archive', 'archive'],
    ['POST', 'dossiers/{dossier}/assignments', 'assign'],
    ['POST', 'dossiers/{dossier}/evidence', 'attach'],
    ['POST', 'dossiers/{dossier}/evidence/withdraw', 'remove'],
    ['GET', 'dossiers/{dossier}/evidence/{evidence}', 'evidenceBody'],
    ['POST', 'dossiers/{dossier}/acts', 'open'],
    ['GET', 'acts/{act}', 'act'],
    ['GET', 'acts/{act}/document', 'document'],
    ['PUT', 'acts/{act}/document', 'replace'],
    ['PATCH', 'acts/{act}/document', 'bind'],
    ['POST', 'acts/{act}/document/validate', 'validate'],
    ['GET', 'acts/{act}/revisions', 'revisions'],
    ['GET', 'acts/{act}/revisions/{revision}', 'revision'],
    ['POST', 'acts/{act}/restorations', 'restore'],
    ['POST', 'acts/{act}/reviews', 'review'],
    ['POST', 'acts/{act}/comments', 'comment'],
    ['POST', 'acts/{act}/renders', 'render'],
    ['GET', 'jobs/{job}', 'job'],
    ['GET', 'artifacts/{artifact}', 'artifact'],
    ['GET', 'acts/{act}/audit', 'audit'],
];
foreach ($routes as [$method, $path, $op]) {
    Route::match([$method], $path, OfficeGateway::class)->name($op);
}
