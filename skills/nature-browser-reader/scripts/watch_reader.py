"""Windows per-user supervisor. Forward the reader CLI arguments unchanged."""
import argparse, logging, msvcrt, subprocess, sys, time
from logging.handlers import RotatingFileHandler
from pathlib import Path

def main():
    args=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    args.add_argument('--port',type=int,default=8765)
    port=args.parse_known_args()[0].port
    folder=Path.home()/'.nature-browser-reader'/'runtime'
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/f'{port}.lock').open('a+b') as lock:
        try:
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            return
        logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',
            handlers=[RotatingFileHandler(folder/f'reader-{port}.log',maxBytes=200000,backupCount=2,encoding='utf8')])
        cmd=[str(Path(sys.executable).with_name('python.exe')),'-X','utf8',str(Path(__file__).with_name('serve_reader.py')),*sys.argv[1:]]
        delay=2
        while True:
            start=time.monotonic()
            try:
                with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW,text=True,encoding='utf8',errors='replace') as proc:
                    logging.info('Reader PID %s',proc.pid)
                    for line in proc.stdout:
                        logging.info('%s',line.rstrip())
                    logging.warning('Exit %s',proc.wait())
            except OSError:
                logging.exception('Launch failed')
            delay=2 if time.monotonic()-start>15 else min(60,delay*2)
            time.sleep(delay)

if __name__=='__main__':
    main()
