<?php
/** Verify every artificial office's filing row, audit and command, then re-run the
 * chronological rules using a transaction-scoped reader. No source file is modified. */
require dirname(__DIR__) . '/vendor/autoload.php';
use App\Services\{Db,Office,Money};
if (getenv('AX_DEMO')!=='1' || !str_ends_with(getenv('AX_PG_DATABASE')?:'','_qa') || count($argv)!==2) exit(2);
function must($cond,$why) { if(!$cond)throw new RuntimeException('Invalid tracking evidence: '.$why); }
$db=new Db();
$stats=['offices'=>0,'files'=>0,'filings'=>0,'claims'=>0,'cycles'=>0,'reviewed'=>0,'stale'=>0,'references'=>0];
$leaves=[];
foreach(['oran','tlemcen'] as $o){
    $db->tx(function()use($db,$o,&$stats,&$leaves){
        $db->q('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY');
        $db->tenant($o);
        $app=new Office($db,['office'=>$o,'id'=>'reviewer','duty'=>'reviewer']);
        $stats['offices']++;
        $sources=$db->all('SELECT DISTINCT act_id FROM filings ORDER BY act_id');
        $seen=0;
        foreach ($sources as $source){
            $id=$source['act_id'];$file=$app->invoke('axTracking',['act'=>$id]);
            $stats['files']++; $stats['filings']+=$file['seq'];$stats['cycles']+=$file['cycles'];
            $stats['reviewed']+=(int)($file['stage']==='done');$stats['stale']+=(int)$file['drift'];
            $rows=$db->all("SELECT f.*,e.action,e.actor_id AS auditwho,e.details,e.aggregate_id,
                        r.actor_id AS receiptwho,r.safe_response,v.ordinal,v.content_sha
                FROM filings f JOIN audit_events e USING(office_id,event_id)
                JOIN receipts r USING(office_id,command_id) JOIN revisions v USING(office_id,act_id,revision_id)
                WHERE f.act_id=? ORDER BY seq",[$id]);
            must(count($rows)===$file['seq'],'coverage');
            foreach($rows as $i=>$r){
                $entry=Db::arr($r['payload']);$event=Db::arr($r['details'])['data'];$receipt=Db::arr($r['safe_response']);
                must($entry===$file['log'][$i] && $r['actor_id']===$r['auditwho'] && $r['actor_id']===$r['receiptwho'],'actor');
                must($r['action']==='FilingRecorded' && $r['aggregate_id']===$file['source']['caseId']
                    && $r['entry_sha']===$event['entrySha'] && $event['seq']===$i+1 && $event['command']===$entry['command']
                    && $event['kind']===$entry['action'] && $event['track']===$entry['track'],'audit');
                must($receipt['schema']==='AXL-RECEIPT/1' && $receipt['trainingOnly'] && $receipt['eventSha']===$entry['sha'] && $receipt['seq']===$i+1,'receipt');
                if($entry['origin']){
                    $orig=$entry['origin'];$led=$orig['ledger'];
                    must($orig['revision']===$r['revision_id'] && $orig['ordinal']===$r['ordinal'] && $orig['content']===$r['content_sha'],'origin');
                    $fin=$db->val('SELECT event_sha FROM money_journal WHERE act_id=? AND seq=?',[$id,$led['seq']]);
                    must($fin===$led['tip'] && $led['posted'],'linked money head');
                    $journal=array_slice(Money::journal($db,$id),0,$led['seq']);
                    $book=Money::run(['mode'=>'read','office'=>$o,'actor'=>['id'=>'reviewer','duty'=>'reviewer'],
                      'actId'=>$id,'typeId'=>'sale.v1','ref'=>$orig['ref'],'head'=>['revisionId'=>$orig['revision']],
                      'entries'=>$journal,'catalog'=>Money::catalog($db)]);
                    must($book['posted']['quoteSha']===$led['quote']['hash'],'quote');
                    foreach(['pending','paid','outstanding']as $k)must($led[$k]===$book['balance']['total'][$k],'historical balance');
                    $amounts=$led['quote']['amounts'];$calc=$book['posted']['calculation'];
                    foreach($calc['lines'] as $line)must($amounts[$line['code']]===$line['amountMinor'],'historical fee');
                    must($amounts['price']===$calc['basisMinor'] && $amounts['total']===$calc['totalMinor'],'historical total');
                }
                $stats['claims']+=(int)($r['evidence_ref']!==null);
                $leaves[]=hash('sha256',Db::js([$r['office_id'],$r['filing_id'],$r['revision_id'],$entry,$receipt,$event]));
                $seen++;
            }
            if($file['current'] && !$file['drift'])foreach($file['current']['slots'] as $k=>$slot)if($k!=='fiscal'&&$slot['state']==='verified')$stats['references']++;
        }
        must((int)$db->val("SELECT count(*) FROM audit_events WHERE action='FilingRecorded'")===$seen,'events');
        must((int)$db->val("SELECT count(*) FROM receipts WHERE safe_response->>'schema'='AXL-RECEIPT/1'")===$seen,'commands');
    });
}
$stats['orderedLeaves']=hash('sha256',implode('',$leaves));
$file=fopen($argv[1],'xb');must($file!==false,'exclusive output');fwrite($file,Db::js($stats)."\n");fclose($file);
echo Db::js($stats),"\n";
