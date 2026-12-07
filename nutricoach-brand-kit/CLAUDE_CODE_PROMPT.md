# NutriCoach görsel yenileme — Claude Code görevi

NutriCoach, Yazio tarzı, AI destekli bir beslenme/diyet web uygulaması. Bu görev **yalnızca görsel bir yenileme**: renk sistemi, tipografi, logo/maskot ve bileşen stilleri değişecek. İş mantığına, API çağrılarına, veri modellerine, route'lara ve form davranışlarına **dokunma**. Metinleri (Türkçe arayüz yazıları) sadece aşağıda açıkça belirtilen yerlerde değiştir.

Marka dosyaları bu promptla birlikte `brand/` klasöründe geliyor (aşağıda "Varlıklar" bölümüne bak).

---

## 0. Başlamadan önce: incele ve plan çıkar

1. Projenin yapısını incele: framework (React/Next/Vue/Svelte vb.), stil yaklaşımı (Tailwind, CSS Modules, styled-components, düz CSS), mevcut tema mekanizması (sitede Açık / Koyu / Sistem seçeneği var; nasıl uygulandığını bul: `data-theme`, `class="dark"`, `prefers-color-scheme` vb.).
2. Kod tabanındaki tüm sabit renkleri bul (`#hex`, `rgb(`, `hsl(`, Tailwind renk sınıfları gibi `bg-green-500`) ve listele.
3. Mevcut `meta theme-color` değeri `#F7F9F6`. Nerede tanımlandığını bul.
4. Bana kısa bir plan göster: hangi dosyaları değiştireceksin, tokenları nereye koyacaksın, tema geçişini nasıl bağlayacaksın. **Onayımı aldıktan sonra** uygulamaya geç.

---

## 1. Tasarım ilkeleri (neden böyle?)

- **Ekranın yıldızı yemek fotoğrafları ve veri.** Arayüz sakin kalsın, renk sadece anlam taşıyan yerlerde olsun. 60-30-10 kuralı: %60 nötr zemin, %30 kart/yüzey, %10 vurgu.
- **Her ekranda tek bir birincil (dolu lavanta) buton olsun**, örneğin "Öğün ekle" ya da "Giriş yap". Diğer butonlar ikincil (açık lavanta zemin) veya ghost olsun.
- **Kırmızı yok.** Kalori ya da makro hedefi aşıldığında kırmızı kullanma, kullanıcıyı suçlu hissettiriyor. Aşım durumunu şeftali/amber tonla (`--warning`) göster. Kırmızı (`--danger`) **yalnızca** silme gibi yıkıcı eylemler ve gerçek hata mesajları için.
- **Makro renkleri her yerde aynı olsun:** protein, karbonhidrat ve yağ ana sayfada, öğün detayında, grafiklerde ve AI koç mesajlarında hep aynı renkle gösterilsin. Makro renkleri markadan bağımsız bir "veri dili".
- **Saf beyaz zemin ve saf siyah zemin kullanma.** Koyu temada derinliği gölgeler değil, yüzey tonları versin.
- **Genel his: dengeli.** Arayüz sade olsun, animasyonlar ölçülü. Kutlama sadece gerçek bir başarıda (günlük hedef tamamlandığında) olsun.

---

## 2. Renk tokenları

Tüm renkleri CSS değişkeni olarak tek bir yerde tanımla (ör. `src/styles/tokens.css` ya da global CSS). Tailwind kullanılıyorsa `tailwind.config` içinde bu değişkenlere bağla (`primary: 'var(--primary)'` gibi). **Bileşenlerde sabit hex kullanma**, her şey token üzerinden gitsin.

Mevcut tema mekanizması neyse onu koru. Açık tema varsayılan, koyu tema mevcut seçiciye bağlansın, "Sistem" seçeneği `prefers-color-scheme` ile çalışsın.

```css
:root {
  /* Zemin ve yüzeyler */
  --bg: #FAF8FC;
  --surface: #FFFFFF;
  --surface-2: #F3F0FA;        /* ikincil kart, input zemini */
  --track: #ECE8F6;            /* halka ve bar arka planı */
  --border: #E7E3F0;

  /* Metin */
  --text: #1F1B2E;
  --text-muted: #6E6880;       /* beyaz/zemin üstünde 5:1+ kontrast */

  /* Marka */
  --brand: #7C6CF2;            /* logo, halka, ikon, seçili durum (dekoratif) */
  --primary: #6C5CE7;          /* birincil buton zemini; beyaz yazıyla 4.86:1 */
  --primary-hover: #5B4BD6;
  --on-primary: #FFFFFF;
  --primary-soft: #ECE8F6;     /* ikincil buton, seçili chip, koç balonu zemini */
  --link: #6450E0;             /* metin içi link / lavanta yazı; 5.28:1 */
  --accent: #FF8F70;           /* şeftali vurgu (dekoratif: rozet, ikon, ışıltı) */
  --accent-text: #C2522F;      /* şeftali tonunda yazı gerekiyorsa; 4.62:1 */

  /* Makrolar (markadan bağımsız veri dili) */
  --protein: #FF8F70;
  --carb: #F7C35F;
  --fat: #5FB8E8;

  /* Durumlar */
  --success: #2FA57A;
  --warning: #F2994A;          /* hedef aşımı: kırmızı DEĞİL */
  --warning-soft: #FFF1E6;
  --danger: #C93A50;           /* sadece silme / gerçek hata */

  /* Odak */
  --focus-ring: 0 0 0 3px rgba(124, 108, 242, 0.35);
}

[data-theme="dark"] {           /* projedeki mevcut koyu tema seçicisine uyarla */
  --bg: #13111C;
  --surface: #1D1A29;
  --surface-2: #26223A;
  --track: #2E2944;
  --border: #2E2944;

  --text: #F3F1FA;
  --text-muted: #A39DB8;

  --brand: #9A8CFF;
  --primary: #9A8CFF;
  --primary-hover: #AFA3FF;
  --on-primary: #16122E;       /* koyu temada buton yazısı koyu; 6.5:1 */
  --primary-soft: #2A2546;
  --link: #B3A8FF;
  --accent: #FFA285;
  --accent-text: #FFA285;

  --protein: #FF9C80;
  --carb: #FAD06F;
  --fat: #74C6F0;

  --success: #4CC795;
  --warning: #FFAD66;
  --warning-soft: #3A2A1E;
  --danger: #FF6B81;

  --focus-ring: 0 0 0 3px rgba(154, 140, 255, 0.45);
}
```

`meta theme-color` değerini güncelle:

```html
<meta name="theme-color" content="#FAF8FC" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#13111C" media="(prefers-color-scheme: dark)">
```

Varsa `manifest.json` / `site.webmanifest` içindeki `theme_color` → `#7C6CF2`, `background_color` → `#FAF8FC`.

---

## 3. Tipografi

- Font: **Plus Jakarta Sans** (Google Fonts), ağırlıklar 400, 500, 600, 700. Next.js varsa `next/font/google` kullan, yoksa `<link>` ile `display=swap` olacak şekilde yükle. Yedek font zinciri: `'Plus Jakarta Sans', Inter, system-ui, -apple-system, sans-serif`.
- Tüm sayısal değerlerde (kalori, gram, yüzde, kilo) `font-variant-numeric: tabular-nums;` kullan. Böylece sayılar değişirken genişlikleri oynamaz.
- Ölçek:
  - Hero sayı (kalan kalori): 36–40px, 700
  - Sayfa başlığı: 24px, 700
  - Kart başlığı: 17px, 600
  - Gövde: 15–16px, 400, line-height 1.5
  - Yardımcı/etiket: 13px, 500, `--text-muted`
- Başlıklarda hafif sıkı harf aralığı (`letter-spacing: -0.01em` / büyük başlıkta `-0.02em`).
- Her ekranda tek bir büyük sayı olsun (kalan kalori). Diğer her şey ona hizmet etsin.

---

## 4. Şekil, boşluk, gölge, hareket

```css
:root {
  --radius-sm: 10px;    /* chip, küçük buton */
  --radius-md: 14px;    /* buton, input */
  --radius-lg: 20px;    /* kart */
  --radius-xl: 28px;    /* büyük hero kart, modal */
  --space: 4px;         /* 4'ün katları: 8, 12, 16, 20, 24, 32 */
  --shadow-card: 0 1px 2px rgba(31, 27, 46, 0.04), 0 4px 16px rgba(31, 27, 46, 0.04);
  --ease-out: cubic-bezier(0.22, 1, 0.36, 1);
  --dur-fast: 150ms;
  --dur-base: 250ms;
  --dur-ring: 700ms;
}
[data-theme="dark"] { --shadow-card: none; }
```

- Kartlarda kalın gölge yok. Açık temada çok hafif gölge ya da 1px `--border` kullan, koyu temada sadece yüzey tonu farkı olsun.
- Kart iç boşluğu 16–20px, kartlar arası 12–16px.
- `prefers-reduced-motion: reduce` açıksa tüm animasyonları kapat ya da anlık geçişe çevir.

---

## 5. Bileşen kuralları

**Butonlar**
- Birincil: `--primary` zemin, `--on-primary` yazı, `--radius-md`, yükseklik 48px, 600 ağırlık. Hover'da `--primary-hover`, basılıyken `transform: scale(0.98)`.
- İkincil: `--primary-soft` zemin, `--link` yazı.
- Ghost: şeffaf zemin, `--text` yazı, hover'da `--surface-2`.
- Yıkıcı (sil): `--danger` yazılı ghost buton, onay modalinde dolu `--danger`.
- Odak: tüm etkileşimli öğelerde `:focus-visible { box-shadow: var(--focus-ring); outline: none; }`.

**Input'lar**
- `--surface-2` zemin, 1px `--border`, `--radius-md`, yükseklik 48px. Odakta border `--brand`, artı focus ring. Placeholder `--text-muted`.

**Kalori halkası (ana sayfa)**
- SVG ile çiz, `stroke-linecap: round`, kalınlık yaklaşık çapın %10'u. Track `--track`, dolu kısım `--brand`.
- Ortada kalan kalori (hero sayı) ve altında "kcal kaldı" (`--text-muted`).
- Hedef aşıldığında dolu kısım `--warning` olsun, ortadaki etiket "kcal fazla" yazsın. Asla kırmızı kullanma.
- Sayfa açıldığında halka 0'dan değerine `--dur-ring` süresinde `--ease-out` ile dolsun.

**Makro barları**
- Her makro için etiket + değer (ör. "Protein 84 / 120 g") + ince bar (6–8px, yuvarlak uçlu). Renkler `--protein`, `--carb`, `--fat`, track `--track`.
- Rengin yanında her zaman metin etiketi olsun. Anlam sadece renge bağlı kalmasın.
- Makro dağılımı donut grafikse aynı üç rengi kullan, dilimler arasında 2px boşluk bırak.

**Öğün kartları**
- Yemek fotoğrafı solda ya da üstte, `--radius-md` köşeli, `object-fit: cover`. Fotoğraf kartın en baskın öğesi olsun.
- Kalori sağda, tabular-nums. Makrolar küçük renkli noktalar + gram değeri şeklinde gösterilsin.

**AI koç sohbeti**
- Koç mesajları: solda `coach-avatar.svg` (32–36px yuvarlak), balon zemini `--primary-soft`, yazı `--text`, `--radius-lg` (avatar tarafındaki alt köşe 6px).
- Kullanıcı mesajları: sağda, `--primary` zemin, `--on-primary` yazı.
- Koç mesajında makro geçiyorsa (ör. "protein"), makro rengiyle küçük bir nokta ya da chip kullanılabilir.
- "Yazıyor…" göstergesi: avatarın yanında üç nokta, `--brand` renginde yumuşak nabız animasyonu.

**Navigasyon**
- Alt tab bar (mobil) veya üst bar: `--surface` zemin, üstte 1px `--border`. Aktif sekme ikonu ve yazısı `--brand`, pasifler `--text-muted`.

**Tema seçici (Açık / Koyu / Sistem)**
- Mevcut seçiciyi koru, `--surface-2` zeminli segmented control olarak stillendir. Seçili segment `--surface` zemin + hafif gölge.

---

## 6. Logo ve maskot (Avokado)

Varlıkları `public/brand/` (ya da projedeki statik klasör neyse) altına kopyala:

| Dosya | Kullanım yeri |
|---|---|
| `logo-horizontal.svg` | Açık temada üst bar / login başlığı |
| `logo-horizontal-dark.svg` | Koyu temada üst bar / login başlığı |
| `logo-mark.svg` | Küçük alanlar, yükleme ekranı |
| `app-icon.svg` | Favicon (SVG), PWA ikon kaynağı |
| `favicon-32.png`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png` | Favicon fallback, iOS ana ekran, manifest ikonları |
| `coach-avatar.svg` | AI koç mesajlarının avatarı |
| `mascot-default.svg` | Login ekranı karşılama görseli |
| `mascot-thinking.svg` | Boş durumlar |
| `mascot-happy.svg` | Kutlama anı |
| `mascot-coach.svg` | Koç tanıtımı / onboarding (varsa) |

Not: Yatay logolardaki "NutriCoach" yazısı SVG içinde Plus Jakarta Sans fontuyla `<text>` olarak duruyor. Font sayfada yüklü olduğu için düzgün görünecek. İstersen logoyu `logo-mark.svg` + HTML metin ("Nutri" `--text`, "Coach" `--brand`, 700 ağırlık) olarak da kurabilirsin, bu tema geçişinde daha esnek olur. Hangisi daha temizse onu seç.

`<head>` içine favicon'ları ekle:

```html
<link rel="icon" href="/brand/app-icon.svg" type="image/svg+xml">
<link rel="icon" href="/brand/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/brand/apple-touch-icon.png">
```

**Maskot nerede görünecek (bu yerler dışında kullanma, aşırıya kaçmasın):**

1. **Login / kayıt ekranı:** Mevcut başlığın ("İyi hissetmek, bir öğünle başlar.") üstünde ya da yanında `mascot-default.svg`, 120–160px. Sayfa açılırken hafif bir yukarı-aşağı süzülme animasyonu (4–6px, 3s, sonsuz, ease-in-out) olabilir. Reduced-motion'da animasyonu kapat.
2. **AI koç avatarı:** Tüm koç mesajlarında `coach-avatar.svg`.
3. **Boş durumlar:** Gün içinde henüz öğün yokken, geçmiş boşken vb. `mascot-thinking.svg` (96–120px) + kısa davet metni + tek bir birincil buton. Örnek metin: "Bugün henüz bir şey eklemedin. İlk öğününün fotoğrafını çek, gerisini ben hallederim." Buton: "Öğün ekle".
4. **Kutlama:** Günlük kalori hedefi aralığında kalınıp gün tamamlandığında (ya da protein hedefine ulaşıldığında) küçük bir kart/toast içinde `mascot-happy.svg` + "Bugünkü hedefini tutturdun!" mesajı. Hafif bir konfeti ya da ışıltı animasyonu olabilir (tercihen hafif bir kütüphane veya CSS ile). **Günde en fazla bir kez** göster, `localStorage` ile tarih bazlı kontrol et. Ekranı kaplayan modal kullanma.

---

## 7. Metin tonu (sadece bu kısımlar)

- Hedef aşımı mesajları suçlayıcı olmasın. "Limiti aştın" yerine "Bugün 120 kcal fazla, yarın dengeleriz" gibi destekleyici ve samimi bir dil kullan.
- Buton metinleri fiille başlasın ve kısa olsun: "Öğün ekle", "Giriş yap", "Kayıt ol".
- Diğer mevcut metinlere dokunma.

---

## 8. Erişilebilirlik ve kalite

- Gövde metni ve tüm buton yazıları WCAG AA (4.5:1) sınırını geçmeli. Yukarıdaki tokenlar buna göre seçildi, yeni renk ekleyeceksen kontrol et.
- Dekoratif maskot görselleri `alt=""` ya da `aria-hidden="true"` olsun. Logolar `alt="NutriCoach"` olsun.
- Dokunma hedefleri en az 44×44px.
- Responsive: mobil öncelikli (375px), masaüstünde içerik maksimum ~480–560px genişlikte ortalansın (uygulama hissi bozulmasın).

---

## 9. Kabul kriterleri (bitirmeden önce kontrol et)

- [ ] Bileşenlerde hiç sabit hex/rgb renk kalmadı, hepsi token üzerinden geliyor.
- [ ] Açık, Koyu ve Sistem temaları çalışıyor. Koyu temada okunamayan metin yok.
- [ ] Her ekranda en fazla bir birincil buton var.
- [ ] Hedef aşımında kırmızı yok, `--warning` kullanılıyor.
- [ ] Protein/karb/yağ renkleri tüm ekranlarda tutarlı ve her zaman metin etiketiyle birlikte.
- [ ] Plus Jakarta Sans yükleniyor, sayılar tabular-nums.
- [ ] Favicon, apple-touch-icon, manifest ikonları ve `theme-color` güncellendi.
- [ ] Maskot sadece 6. bölümdeki dört yerde kullanılıyor, kutlama günde bir kez.
- [ ] `prefers-reduced-motion` destekleniyor.
- [ ] Mevcut işlevler bozulmadı: giriş, kayıt, öğün ekleme (fotoğraf yükleme), AI koç sohbeti, tema değiştirme. Varsa testleri ve build'i çalıştır.
- [ ] Sonunda değişen dosyaların kısa bir özetini ve açık/koyu temada login, ana sayfa ve koç ekranının ekran görüntülerini (alabiliyorsan) göster.
