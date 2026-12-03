/*
  GitHub Pages Review 設定（可公開；不要放 Secret / service_role key，也不要放密碼）

  1) SUPABASE_URL：Settings → Data API 的 Project URL
  2) SUPABASE_ANON_KEY：Settings → API Keys 的 Publishable key（sb_publishable_...）
     不要用 Secret key。

  登入畫面只問密碼。頁面會用你輸入的密碼，依序試 TEAM_LOGIN_EMAILS。
  這些 email 不是密碼，可以公開。密碼只放在 Supabase Authentication，不要寫進這個檔案。
  每個 email 都要先有 Supabase 帳號，並寫進 public.team_members。
  步驟見 SETUP.md。
*/
window.REVIEW_CONFIG = {
  SUPABASE_URL: "https://telxfakoomkscqzhqgto.supabase.co",
  SUPABASE_ANON_KEY: "sb_publishable_mp3XIM9dNud_vAceBmJzuQ_FN7_pTBr",
  TEAM_LOGIN_EMAILS: [
    "cdw930928@gmail.com",
    "g2518888@gmail.com",
  ],
  ITEMS_CSV_URL: "items.csv",
  AI_PRESCREEN_URL: "ai_prescreen.json",
  DATASET_ID: "ptt_candidate",
  STAGE2_ITEMS_CSV_URL: "stage2_items.csv",
  STAGE2_DATASET_ID: "ptt_stage2_keyword",
};
