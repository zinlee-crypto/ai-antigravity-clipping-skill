import json,os,subprocess,sys
from PIL import Image,ImageDraw,ImageFont
def font(sz,bold=True):
 for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]:
  if os.path.exists(p): return ImageFont.truetype(p,sz)
 return ImageFont.load_default()
def pill(path):
 im=Image.new("RGBA",(980,110),(0,0,0,0)); d=ImageDraw.Draw(im)
 d.rounded_rectangle([5,5,975,105],radius=52,fill=(18,18,18,225))
 t="Freecash Christmas Express"; f=font(52)
 w=d.textlength(t,font=f); x=(980-w)/2+30
 # simple tree glyph drawn as triangles+trunk (emoji font not guaranteed on runner)
 cx=x-55; d.polygon([(cx,18),(cx-26,58),(cx+26,58)],fill=(46,204,113,255)); d.polygon([(cx,38),(cx-30,80),(cx+30,80)],fill=(39,174,96,255)); d.rectangle([cx-6,80,cx+6,94],fill=(150,90,40,255))
 d.text((x,27),t,font=f,fill=(255,255,255,255)); im.save(path)
def ts(s):
 h=int(s//3600); m=int(s%3600//60); sec=s%60
 return f"{h}:{m:02d}:{sec:05.2f}"
def ass(path,hook,words,dur):
 lines=["[Script Info]","ScriptType: v4.00+","PlayResX: 1080","PlayResY: 1920","","[V4+ Styles]",
 "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
 "Style: Hook,DejaVu Sans,84,&H0000FFFF,&H0000FFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,7,0,8,40,40,190,1",
 "Style: Kara,DejaVu Sans,76,&H00FFFFFF,&H0000FFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,7,0,2,50,50,110,1","",
 "[Events]","Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
 lines.append(f"Dialogue: 1,{ts(0)},{ts(min(3,dur))},Hook,,0,0,0,,{hook.upper()}")
 groups=[]
 for i in range(0,len(words),3): groups.append(words[i:i+3])
 for g in groups:
  for j,w in enumerate(g):
   st=w["start"]; en=w["end"]
   if j+1<len(g): en=max(en,g[j+1]["start"])
   elif groups.index(g)+1<len(groups): en=max(en,groups[groups.index(g)+1][0]["start"])
   txt=" ".join((("{\\c&H0000FFFF&}"+x["word"].upper()+"{\\c&H00FFFFFF&}") if x is w else x["word"].upper()) for x in g)
   lines.append(f"Dialogue: 0,{ts(st)},{ts(min(en,dur))},Kara,,0,0,0,,{txt}")
 open(path,"w").write("\n".join(lines))
def main():
 cfg=json.load(open(sys.argv[1])); base=os.path.dirname(os.path.abspath(sys.argv[1]))
 tr=None; out=os.path.join(base,"out")
 a=sys.argv[2:]
 if "--transcript" in a: tr=json.load(open(a[a.index("--transcript")+1]))
 if "--out" in a: out=a[a.index("--out")+1]
 os.makedirs(out,exist_ok=True); pill(os.path.join(out,"pill.png"))
 src=os.path.join(base,cfg["video"]); man=[]
 for c in cfg["clips"]:
  dur=c["end"]-c["start"]; words=[]
  if tr: words=[{"word":w["word"],"start":round(w["start"]-c["start"],2),"end":round(w["end"]-c["start"],2)} for w in tr.get("words",[]) if c["start"]-0.05<=w["start"]<c["end"]]
  ap=os.path.join(out,f"clip-{c['id']}.ass"); ass(ap,c.get("hook",""),words,dur)
  fx=c.get("focus_x",0.5)
  if c.get("reframe")=="fit":
   vf="[0:v]split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=40,eq=brightness=-0.25[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2"
  else:
   vf=f"[0:v]scale=-2:1920,crop=1080:1920:x='max(0,min(iw-1080,(iw-1080)*{fx}))':y=0"
  vf+=f",drawbox=x=0:y=1540:w=1080:h=380:color=black@1:t=fill,subtitles='{ap}'[v0];[v0][1:v]overlay=(W-w)/2:36[v]"
  dst=os.path.join(out,f"clip-{c['id']}.mp4")
  cmd=["ffmpeg","-y","-ss",str(c["start"]),"-to",str(c["end"]),"-i",src,"-loop","1","-i",os.path.join(out,"pill.png"),"-filter_complex",vf,"-map","[v]","-map","0:a","-af","highpass=f=80,loudnorm=I=-14:TP=-1:LRA=11,afade=t=in:d=0.01,afade=t=out:st="+str(max(0,dur-0.01))+":d=0.01","-c:v","libx264","-profile:v","high","-pix_fmt","yuv420p","-crf","19","-preset","medium","-c:a","aac","-ar","48000","-shortest","-movflags","+faststart",dst]
  print(" ".join(cmd)); subprocess.run(cmd,check=True)
  man.append({"id":c["id"],"file":dst,"duration":dur,"title":c.get("title"),"caption":c.get("caption")})
  subprocess.run(["ffmpeg","-y","-v","error","-i",dst,"-vf","fps=1/2,scale=270:480,tile=4x2","-frames:v","1",os.path.join(out,f"contact-{c['id']}.jpg")],check=False)
 json.dump(man,open(os.path.join(out,"manifest.json"),"w"),indent=1)
if __name__=="__main__": main()
