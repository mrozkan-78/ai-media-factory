"""Kullanıcı fotoğrafından vektör tarzı avatar adayları (SDXL img2img, yerel; yüz tanıma modeli YOK).
Kullanım: python avatar_sdxl.py <kisisel_klasor> <sdxl_model_klasoru>
Yöntem: yakın kırpma -> renk tabanlı kişi maskesi (r-b farkı + parlaklık) -> sade zemin -> medyan + posterize
(çizim görünümünü tetikler) -> img2img güç 0.75-0.8, sabit tohumlar. Fotoğraf/çıktılar kişisel veridir, git dışı.
Not: kırpma kutusu IMG_6388 içindir; başka fotoğrafta kutuyu güncelle."""
import sys, torch, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from diffusers import StableDiffusionXLImg2ImgPipeline
K=sys.argv[1]; MODEL=sys.argv[2]; A=f"{K}/is/avatar"
im=ImageOps.exif_transpose(Image.open(f"{K}/girdi/IMG_6388.jpeg")).convert("RGB")
init=im.crop((1709,2380,3109,3780)).resize((1024,1024),Image.LANCZOS)
a=np.asarray(init).astype(int); r,g,b=a[...,0],a[...,1],a[...,2]; br=(r+g+b)/3
person=(((r-b)>10)&(br<195))|(br<70)
ell=Image.new("L",init.size,0); d=ImageDraw.Draw(ell)
d.ellipse((262,90,762,760),fill=255); d.ellipse((-80,730,1104,1560),fill=255)
pm=person&(np.asarray(ell)>0)
force=Image.new("L",init.size,0); ImageDraw.Draw(force).polygon([(420,640),(604,640),(700,1024),(324,1024)],fill=255)
pm=pm|(np.asarray(force)>0)
m=Image.fromarray(pm.astype(np.uint8)*255)
for f in (ImageFilter.MinFilter(5),ImageFilter.MaxFilter(15),ImageFilter.MinFilter(11),ImageFilter.GaussianBlur(3)): m=m.filter(f)
m.save(f"{A}/maske2.png")
bg=Image.new("RGB",init.size,(245,242,234)); prep=Image.composite(init,bg,m)
prep=ImageOps.posterize(prep.filter(ImageFilter.MedianFilter(11)),4); prep.save(f"{A}/kaynak_hazir4.jpg",quality=90)
pipe=StableDiffusionXLImg2ImgPipeline.from_pretrained(MODEL,torch_dtype=torch.float16,variant="fp16",use_safetensors=True)
pipe.enable_model_cpu_offload()
prompt=("flat 2D vector cartoon avatar illustration, bold clean outlines, flat color fills, no gradients, simple shapes, "
 "young man in his early twenties, clean-shaven, light ash brown short textured hair lifted on top, short sides, "
 "straight thick eyebrows, hazel eyes, fair skin, slim face, defined jaw, black jacket, light pink t-shirt, friendly smile, "
 "head and shoulders portrait, centered, plain solid off-white background")
neg=("photo, photograph, photorealistic, realistic, detailed skin, beard, stubble, mustache, goatee, old, wrinkles, black hair, dark brown hair, "
 "halo, glow, shadow behind head, gradient background, sky, city, blurry, deformed, text, watermark, logo, sunglasses")
for st in (0.75,0.8):
    for seed in (21,5,48):
        gg=torch.Generator("cpu").manual_seed(seed)
        out=pipe(prompt=prompt,negative_prompt=neg,image=prep,strength=st,guidance_scale=8.0,num_inference_steps=40,generator=gg).images[0]
        out.save(f"{A}/X_s{int(st*100)}_t{seed}.png"); print(st,seed,flush=True)
