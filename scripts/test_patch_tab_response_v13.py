import hashlib, importlib.util, json, os, tempfile, unittest, warnings
warnings.simplefilter("ignore", ResourceWarning)
from unittest import mock
P=os.path.join(os.path.dirname(__file__),'patch_tab_response_v13.py')
spec=importlib.util.spec_from_file_location('v13',P); v=importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
def vi(n): return v.encode_varint(n)
def fld(n,w): return vi((n<<3)|w)
def ld(n,b): return fld(n,2)+vi(len(b))+b
def var(n,x): return fld(n,0)+vi(x)
def group(n,inside): return fld(n,3)+inside+fld(n,4)
def sha(b): return hashlib.sha256(b).hexdigest()
class ParserTests(unittest.TestCase):
 def bad(self,b):
  with self.assertRaises(ValueError): v.parse_message(b)
 def test_scalar_fixed32_fixed64(self):
  x=var(1,150)+fld(2,1)+b'12345678'+fld(3,5)+b'abcd'
  self.assertEqual(v.patch_bytes(x),(x,0))
 def test_exact_payload_only_and_canonical_length(self):
  x=ld(1,v.OLD_DOMAIN)+ld(2,b'x'+v.OLD_DOMAIN)+ld(3,v.NEW_DOMAIN)
  y,n=v.patch_bytes(x)
  self.assertEqual(n,1); self.assertEqual(y,ld(1,v.NEW_DOMAIN)+ld(2,b'x'+v.OLD_DOMAIN)+ld(3,v.NEW_DOMAIN))
  self.assertEqual(len(y)-len(x),17)
 def test_nested_groups_and_target(self):
  x=group(1,var(2,7)+group(3,ld(4,v.OLD_DOMAIN)))
  y,n=v.patch_bytes(x); self.assertEqual(n,1); self.assertIn(v.NEW_DOMAIN,y); v.parse_message(y)
 def test_top_level_end_group(self): self.bad(fld(1,4))
 def test_mismatched_group_end(self): self.bad(fld(1,3)+fld(2,4))
 def test_unclosed_group(self): self.bad(fld(1,3)+var(2,1))
 def test_truncated_varint(self): self.bad(b'\x08\x80')
 def test_overflow_varint(self): self.bad(b'\x08'+b'\xff'*9+b'\x02')
 def test_tenth_byte_continuation(self): self.bad(b'\x08'+b'\x80'*10)
 def test_truncated_length(self): self.bad(fld(1,2)+b'\x05ab')
 def test_truncated_fixed32_and_fixed64(self):
  self.bad(fld(1,5)+b'abc'); self.bad(fld(1,1)+b'123')
 def test_reserved_wire_types(self): self.bad(b'\x0e'); self.bad(b'\x0f')
 def test_field_zero_and_above_max(self):
  self.bad(b'\x00'); self.bad(vi((536870912<<3)|0)+b'\x00')
 def test_depth_32_allowed_33_rejected(self):
  x=var(100,1)
  for _ in range(32): x=group(1,x)
  v.parse_message(x); self.bad(group(1,x))
 def test_multiple_exact_targets(self):
  x=ld(1,v.OLD_DOMAIN)+ld(2,v.OLD_DOMAIN)
  y,n=v.patch_bytes(x); self.assertEqual(n,2); self.assertEqual(y.count(v.NEW_DOMAIN),2)
 def test_non_target_bytes_preserved(self):
  x=var(1,300)+fld(2,1)+b'abcdefgh'+ld(3,b'prefix'+v.OLD_DOMAIN)+fld(4,5)+b'WXYZ'
  y,n=v.patch_bytes(x); self.assertEqual(n,0); self.assertEqual(x,y)


class AssetSchemaTests(unittest.TestCase):
 def test_nested_tab_item_uri_rewrite(self):
  uri=b"intent://"+v.OLD_DOMAIN+b"/watch?v=abc"
  asset=ld(1,ld(1,b"Videos")+ld(2,uri))+var(3,9)
  patched,count=v.patch_asset_bytes(asset)
  self.assertEqual(count,1)
  self.assertIn(b"intent://"+v.NEW_DOMAIN+b"/watch?v=abc",patched)
  self.assertNotIn(v.OLD_DOMAIN,patched)
  v.parse_message(patched)
 def test_reject_domain_outside_uri_schema(self):
  asset=ld(1,ld(1,b"Videos")+ld(2,b"https://"+v.OLD_DOMAIN+b"/watch"))
  with self.assertRaises(ValueError): v.patch_asset_bytes(asset)
 def test_reject_wrong_tab_item_field_numbers(self):
  asset=ld(1,ld(1,b"Videos")+ld(3,b"intent://"+v.OLD_DOMAIN+b"/watch"))
  with self.assertRaises(ValueError): v.patch_asset_bytes(asset)

class TransactionTests(unittest.TestCase):
 def fixture(self,d):
  originals={}
  for i,name in enumerate(v.TARGET_FILES):
   tab_item=ld(1,b"Videos")+ld(2,b"intent://"+v.OLD_DOMAIN+b"/watch?v="+str(i+1).encode())
   data=ld(1,tab_item)+var(2,i+1)
   p=os.path.join(d,name); open(p,'wb').write(data); originals[p]=data
  return originals
 def test_end_to_end_six_files(self):
  with tempfile.TemporaryDirectory() as d:
   originals=self.fixture(d)
   self.assertEqual(v.main([d]),0)
   for p,old in originals.items():
    new=open(p,'rb').read(); self.assertEqual(new.count(v.NEW_DOMAIN),1); self.assertNotIn(v.OLD_DOMAIN,new)
    self.assertEqual(len(new)-len(old),17); v.parse_message(new)
    self.assertFalse(os.path.lexists(p+'.backup'))
   self.assertFalse(os.path.exists(os.path.join(d,v.JOURNAL_FILENAME)))
 def test_missing_file_preflight_changes_nothing(self):
  with tempfile.TemporaryDirectory() as d:
   originals=self.fixture(d); os.unlink(os.path.join(d,v.TARGET_FILES[-1]))
   self.assertEqual(v.main([d]),1)
   for p,b in list(originals.items())[:-1]: self.assertEqual(open(p,'rb').read(),b)
   self.assertFalse(os.path.exists(os.path.join(d,v.JOURNAL_FILENAME)))
 def test_preexisting_backup_refused(self):
  with tempfile.TemporaryDirectory() as d:
   self.fixture(d); p=os.path.join(d,v.TARGET_FILES[0]); open(p+'.backup','wb').write(b'keep')
   self.assertEqual(v.main([d]),1); self.assertEqual(open(p+'.backup','rb').read(),b'keep')
 def test_symlink_target_refused(self):
  with tempfile.TemporaryDirectory() as d:
   originals=self.fixture(d); p=os.path.join(d,v.TARGET_FILES[0]); os.unlink(p); os.symlink(next(iter(originals)),p)
   self.assertEqual(v.main([d]),1)
 def test_journal_schema_rejects_duplicate_or_bad_sha(self):
  with tempfile.TemporaryDirectory() as d:
   self.fixture(d); p=os.path.join(d,v.TARGET_FILES[0])
   state={'version':13,'phase':'preparing','backups':[{'filepath':p,'backup_path':p+'.backup','original_sha':'z'*64}], 'temp_files':[], 'replacements':[]}
   with self.assertRaises(ValueError): v._safe_state(state,d)
 def test_recover_interrupted_replacing_and_repeatable(self):
  with tempfile.TemporaryDirectory() as d:
   state={'version':13,'phase':'replacing','backups':[],'temp_files':[],'replacements':[]}
   for i,name in enumerate(v.TARGET_FILES):
    fp=os.path.join(d,name); old=ld(1,b'old'+bytes([i])); new=ld(1,b'new'+bytes([i]))
    open(fp,'wb').write(new if i<2 else old); bp=fp+'.backup'; open(bp,'wb').write(old)
    tp=os.path.join(d,'.snapdragon-tmp-'+('%032x'%i)); open(tp,'wb').write(new)
    state['backups'].append({'filepath':fp,'backup_path':bp,'original_sha':sha(old)})
    state['temp_files'].append({'filepath':fp,'temp_path':tp,'new_sha':sha(new)})
    state['replacements'].append({'filepath':fp,'temp_path':tp,'new_sha':sha(new)})
   jp=os.path.join(d,v.JOURNAL_FILENAME); json.dump(state,open(jp,'w'))
   v.recover(d,jp,state)
   for b in state['backups']: self.assertEqual(sha(open(b['filepath'],'rb').read()),b['original_sha'])
   self.assertFalse(os.path.exists(jp))
 def test_rollback_survives_restore_replace_failure(self):
  with tempfile.TemporaryDirectory() as d:
   state={'version':13,'phase':'replacing','backups':[],'temp_files':[],'replacements':[]}
   for i,name in enumerate(v.TARGET_FILES):
    fp=os.path.join(d,name); old=ld(1,b'old'+bytes([i])); new=ld(1,b'new'+bytes([i]))
    open(fp,'wb').write(new); bp=fp+'.backup'; open(bp,'wb').write(old)
    tp=os.path.join(d,'.snapdragon-tmp-'+('%032x'%i)); open(tp,'wb').write(new)
    state['backups'].append({'filepath':fp,'backup_path':bp,'original_sha':sha(old)})
    state['temp_files'].append({'filepath':fp,'temp_path':tp,'new_sha':sha(new)})
    state['replacements'].append({'filepath':fp,'temp_path':tp,'new_sha':sha(new)})
   jp=os.path.join(d,v.JOURNAL_FILENAME); json.dump(state,open(jp,'w'))
   real_replace=os.replace; failed=[False]
   def fail_once(src,dst):
    if dst==state['replacements'][0]['filepath'] and not failed[0]:
     failed[0]=True; raise OSError('injected restore failure')
    return real_replace(src,dst)
   with mock.patch.object(v.os,'replace',side_effect=fail_once):
    with self.assertRaises(OSError): v.recover(d,jp,state)
   self.assertTrue(os.path.exists(jp))
   v.recover(d,jp,state)
   for b in state['backups']: self.assertEqual(sha(open(b['filepath'],'rb').read()),b['original_sha'])
 def test_main_rolls_back_after_first_target_replace_failure(self):
  with tempfile.TemporaryDirectory() as d:
   originals=self.fixture(d); real_replace=os.replace; failed=[False]
   first=os.path.join(d,v.TARGET_FILES[0])
   def fail_once(src,dst):
    if dst==first and not failed[0]: failed[0]=True; raise OSError('injected target replace failure')
    return real_replace(src,dst)
   with mock.patch.object(v.os,'replace',side_effect=fail_once):
    self.assertEqual(v.main([d]),1)
   for p,b in originals.items(): self.assertEqual(open(p,'rb').read(),b)
   self.assertFalse(os.path.exists(os.path.join(d,v.JOURNAL_FILENAME)))

 def test_main_rolls_back_after_one_successful_replacement(self):
  with tempfile.TemporaryDirectory() as d:
   originals=self.fixture(d); real_replace=os.replace; second=os.path.join(d,v.TARGET_FILES[1]); failed=[False]
   def fail_once(src,dst):
    if dst==second and not failed[0]: failed[0]=True; raise OSError('injected second target replace failure')
    return real_replace(src,dst)
   with mock.patch.object(v.os,'replace',side_effect=fail_once):
    self.assertEqual(v.main([d]),1)
   for p,b in originals.items(): self.assertEqual(open(p,'rb').read(),b)
   self.assertFalse(os.path.exists(os.path.join(d,v.JOURNAL_FILENAME)))

 def test_main_rolls_back_when_directory_fsync_fails_after_replace(self):
  with tempfile.TemporaryDirectory() as d:
   originals=self.fixture(d); real_replace=os.replace; real_fsync_dir=v._fsync_dir; replaced=[False]; failed=[False]
   first=os.path.join(d,v.TARGET_FILES[0])
   def track_replace(src,dst):
    result=real_replace(src,dst)
    if dst==first: replaced[0]=True
    return result
   def fail_dir_sync(path):
    if path==d and replaced[0] and not failed[0]:
     failed[0]=True
     raise OSError('injected directory fsync failure after replace')
    return real_fsync_dir(path)
   with mock.patch.object(v.os,'replace',side_effect=track_replace), mock.patch.object(v,'_fsync_dir',side_effect=fail_dir_sync):
    self.assertEqual(v.main([d]),1)
   for p,b in originals.items(): self.assertEqual(open(p,'rb').read(),b)
   self.assertFalse(os.path.exists(os.path.join(d,v.JOURNAL_FILENAME)))

 def test_journal_path_traversal_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   self.fixture(d); outside=os.path.join(d,'..','outside')
   state={'version':13,'phase':'preparing','backups':[{'filepath':outside,'backup_path':outside+'.backup','original_sha':'0'*64}], 'temp_files':[], 'replacements':[]}
   with self.assertRaises(ValueError): v._safe_state(state,d)

 def test_committed_mismatch_keeps_journal_and_backup(self):
  with tempfile.TemporaryDirectory() as d:
   fp=os.path.join(d,v.TARGET_FILES[0]); open(fp,'wb').write(b'wrong'); bp=fp+'.backup'; open(bp,'wb').write(b'original')
   tp=os.path.join(d,'.snapdragon-tmp-'+'a'*32); open(tp,'wb').write(b'new')
   # Full six-record committed journal required by schema.
   state={'version':13,'phase':'committed','backups':[],'temp_files':[],'replacements':[]}
   for i,name in enumerate(v.TARGET_FILES):
    q=os.path.join(d,name)
    if i:
     old=b'old'+bytes([i]); new=b'new'+bytes([i]); open(q,'wb').write(new); open(q+'.backup','wb').write(old)
     t=os.path.join(d,'.snapdragon-tmp-'+('%032x'%i)); open(t,'wb').write(new)
    else: old=b'original'; new=b'new'; t=tp
    state['backups'].append({'filepath':q,'backup_path':q+'.backup','original_sha':sha(old)})
    state['temp_files'].append({'filepath':q,'temp_path':t,'new_sha':sha(new)})
    state['replacements'].append({'filepath':q,'temp_path':t,'new_sha':sha(new)})
   jp=os.path.join(d,v.JOURNAL_FILENAME); json.dump(state,open(jp,'w'))
   with self.assertRaises(RuntimeError): v.recover(d,jp,state)
   self.assertTrue(os.path.exists(bp)); self.assertTrue(os.path.exists(jp))

if __name__=='__main__': unittest.main(verbosity=2)