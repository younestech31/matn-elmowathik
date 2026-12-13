<?php
namespace App\Services;
use App\Services\Problem as P;

/** AXL/1. All inputs are re-read from the current dossier inside Office's transaction.
 * Desk identity/ACL and key retry checks run first. Never accept a caller's price,
 * office, role, revision snapshot, projected filing status, or reference sequence. */
trait Tracking
{
    private function trackingItem(array $d, ?array $a=null): array
    {
        $id=$d['dossier_id'];
        $a ??= $this->act($id);
        $book=Money::execute($this,'moneyBook',[],[],$d,$this->head($a),$a['doc']);
        // Omit payment details from the subsequent tracking request.
        $cash=array_intersect_key($book,array_flip(['seq','last','posted','balance']));
        return [
            'head'=>$this->head($a),
            'ref'=>$d['intake_ref'],
            'asset'=>$d['form']['type'],
            'archived'=>$d['archived'],
            'ready'=>$this->validateDoc($a,$id)['ready'],
            'book'=>$cash,
            'log'=>array_map(fn($r)=>Db::arr($r['payload']),$this->db->all(
                'SELECT payload FROM filings WHERE act_id=? ORDER BY seq',[$a['act_id']])),
        ];
    }
    private function trackingContext(): array
    {
        return ['at'=>gmdate('c'),'actor'=>['id'=>$this->m,'duty'=>$this->role],'office'=>$this->o];
    }
    public function trackingRead(string $op,?array $d,array $data=[]): array
    {
        $context=$this->trackingContext();
        if ($d!==null) {
            $value=Db::rules('flow',['flow'=>$context+[
                'mode'=>$op==='axPaper'?'paper':'read','item'=>$this->trackingItem($d)]]);
            return $value;
        }
        $files=$this->db->all('SELECT d.* FROM dossiers d JOIN assignments s USING(office_id,dossier_id)
            JOIN acts a USING(office_id,dossier_id) WHERE s.member_id=? ORDER BY d.intake_ref LIMIT 101',[$this->m]);
        P::require(count($files)<=100,'هذا المختبر مخصص لمئة ملف مكلّف به كحد أقصى.','FLOW_LIMIT');
        $items=[];
        foreach($files as $row){
            $row['form']=Db::arr($row['form']);
            $item=$this->trackingItem($row);
            if ($op==='axPeriod') {
                // Summarize each separately before crossing the worker socket again.
                $file=Db::rules('flow',['flow'=>$context+['mode'=>'read','item'=>$item]]);
                unset($file['log']); $items[]=$file;
            } else {
                $items[]=Db::rules('flow',['flow'=>$context+['mode'=>'card','item'=>$item]]);
            }
        }
        if($op==='axPeriod')return Db::rules('flow',['flow'=>$context+['mode'=>'period','items'=>$items,'body'=>$data]]);
        return ['items'=>$items,'office'=>$this->o,'asOf'=>$context['at']];
    }
    private function trackingWrite(string $op,array $d,array $data,string $tag): array
    {
        $item=$this->trackingItem($d);
        $flow=$this->trackingContext()+['mode'=>'write','op'=>$op,'item'=>$item,'tag'=>$tag,
            'command'=>$this->command,'body'=>$data,'id'=>Db::id('fl')];
        $response=Db::rules('flow',['flow'=>$flow]);
        $row=$response['event'];
        $event=$this->event($d['dossier_id'],'FilingRecorded',[
            'seq'=>$row['seq'],'entrySha'=>$row['sha'],'track'=>$row['track'],'kind'=>$row['action']]);
        try {
            $this->db->q('INSERT INTO filings (office_id,filing_id,act_id,revision_id,channel,state,evidence_ref,created_at,
                seq,actor_id,command_id,event_id,entry_sha,payload) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                [$this->o,$row['id'],$row['act'],$item['head']['revisionId'],$row['track'],$row['action'],
                $row['data']['ref']??null,$row['at'],$row['seq'],$this->m,$this->command,$event,$row['sha'],Db::js($row)]);
        } catch (\PDOException $e) {
            if($e->getCode()==='23505')throw new P(409,'FLOW_REF','سبق استخدام هذا المرجع أو تغيّرت المتابعة. حدّث الملف وأدخل مرجعًا مميزًا.');
            throw $e;
        }
        return $response['receipt'];
    }
    private function guardTrackingArchive(array $d,?array $a): void
    {
        if(!$a || !$this->db->val('SELECT true FROM filings WHERE act_id=? LIMIT 1',[$a['act_id']]))return;
        $card=Db::rules('flow',['flow'=>$this->trackingContext()+['mode'=>'card','item'=>$this->trackingItem($d,$a)]]);
        P::require($card['stage']==='done','أكمل دورة المتابعة النشطة وراجع ورقة العمل قبل أرشفة الملف.','FLOW_OPEN',409);
    }
}
