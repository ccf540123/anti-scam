# 研究小組審查設定

公開網站在 `docs/index.html`。審查頁在 `docs/review/index.html`，只給研究小組。

登入畫面只問密碼。可以登入的 email 寫在 `docs/review/config.js` 的 `TEAM_LOGIN_EMAILS`。頁面會用你輸入的密碼，從名單第一個 email 開始試，密碼對上誰就用那個帳號進去。這些 email 可以公開。密碼只放在 Supabase，不要寫進 GitHub、設定檔或前端程式。

沒有登入的人仍然讀不到、也改不了審查資料。資料庫用 `team_members` 和 RLS 把權限鎖在已登入、而且在名單裡的帳號。

## 1. 在 Supabase 執行遷移

1. 打開 SQL Editor
2. 貼上 `supabase/migrations/20261126120000_team_review_and_crowd.sql`
3. Run

這段 SQL 可以重複執行。它不會刪除既有的 `ptt_review_answers` 列。

## 2. 一次把組員加進名單

登入頁不問 email。每個人用自己 Supabase 帳號的密碼。密碼對上名單裡的哪一個 email，就用那個帳號進去。兩個人不要設成同一組密碼，不然會進到名單上的第一個帳號。

目前名單：

- `cdw930928@gmail.com`：Authentication 裡已經有這個帳號，也已經寫進 `team_members`。
- `g2518888@gmail.com`：Authentication 裡還沒有這個帳號，所以還沒寫進名單。

請建立還沒有的帳號：

1. 打開這個專案的 Supabase 後台。
2. 左邊點 **Authentication**，再點 **Users**。
3. 點 **Add user**，選建立新使用者。
4. Email 填 `g2518888@gmail.com`。
5. 為這個人設一組密碼，用安全的方式告訴本人。不要把密碼寫進 GitHub。
6. 勾選 **Auto Confirm User**（自動確認）。這樣不用收驗證信就能登入。
7. 按下建立。
8. 左邊點 **SQL Editor**，貼上下面這段，按 **Run**。這段會一次把兩個已經存在的帳號加進名單。已經在名單裡的人不會被刪掉，也不會刪除審查答案。

```sql
insert into public.team_members (user_id, email)
select id, email
from auth.users
where lower(email) in (
  lower('cdw930928@gmail.com'),
  lower('g2518888@gmail.com')
)
on conflict (user_id) do update set email = excluded.email;
```

9. 打開審查頁，只輸入自己的密碼。密碼錯會停在登入畫面。密碼對，而且該帳號有做第 8 步，才會進審查。

之後要再加人，把 email 加進 `docs/review/config.js` 的 `TEAM_LOGIN_EMAILS`，在 Authentication 建立同一個 email，再把上面 SQL 的名單補上那個 email 後執行一次。

密碼正確但還沒進 `team_members` 時，頁面會把人送回登入畫面。

## 3. 部署投稿 Edge Function

在專案根目錄（已安裝 Supabase CLI，且已 `supabase login`）：

```bash
supabase link --project-ref telxfakoomkscqzhqgto
supabase functions deploy submit-scam-experience --no-verify-jwt
```

`--no-verify-jwt` 是因為這支函式開放給沒有登入的訪客。寫入仍用伺服器上的 service role，金鑰不會進到前端。

設定 Gemini 金鑰（沒有這把金鑰時，投稿仍會存檔，`ai_status` 為 `pending_key`）：

```bash
supabase secrets set GEMINI_API_KEY=你的金鑰
```

可選，用來給 IP 雜湊加鹽：

```bash
supabase secrets set SUBMISSION_HASH_SALT=一串隨機文字
```

不要把這兩個值寫進 GitHub。

## 4. 打開頁面

- 公開網站：https://ccf540123.github.io/anti-scam/
- 研究分析舊網址會轉到：https://ccf540123.github.io/anti-scam/#analysis
- 審查：https://ccf540123.github.io/anti-scam/review/
