"""Safe CLI for Direwolf Station. No raw commands or firmware operations."""
import argparse,json,sys
from . import controller as C
from .settings import patch
from .hidraw import list_devices

def main(argv=None):
    p=argparse.ArgumentParser(prog='direwolf-cli');sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('scan')
    for name in ('info','dump','backup','apply','restore'):
        s=sub.add_parser(name);s.add_argument('--slot',type=int,choices=range(4),default=0)
        if name in ('apply','restore'):
            s.add_argument('file');s.add_argument('--dry-run',action='store_true');s.add_argument('--ram',action='store_true')
    args=p.parse_args(argv)
    try:
        if args.cmd=='scan':
            for d in list_devices():
                if d.is_flydigi_dinput:print(d.describe())
            return 0
        info,cfg=C.read(args.slot)
        if args.cmd=='info':print(f'{info.model_name} | firmware {info.firmware} | battery raw {info.battery} | {info.connection_name} | {info.mode}')
        elif args.cmd=='dump':print(cfg.summary())
        elif args.cmd=='backup':print(C.backup(cfg.to_bytes(),info,args.slot))
        else:
            from pathlib import Path
            if args.cmd=='apply':new=patch(cfg,json.loads(Path(args.file).read_text())).to_bytes()
            else:new=C.restore_patch(cfg.to_bytes(),C.load_backup(args.file,info.device_id).to_bytes())
            from .settings import diff
            print(f'Changed bytes: {diff(cfg.to_bytes(),new)}')
            if args.dry_run:print('Dry run: no config write.');return 0
            path,check=C.apply(cfg.to_bytes(),new,args.slot,not args.ram)
            print('Verified read-back. Backup:',path);print(check.summary())
        return 0
    except Exception as e:print(str(e),file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
