import sqlite3, pandas as pd
c = sqlite3.connect('data/raw/telegram_raw.db')
m = pd.read_sql("""select m.channel, m.message_id, m.measured_at, m.views, p.post_date_utc
                   from measurements m join posts p using(channel, message_id)
                   where p.is_deleted=0 and m.views is not null""", c)
m['age_h'] = (pd.to_datetime(m.measured_at) - pd.to_datetime(m.post_date_utc)).dt.total_seconds() / 3600
key = ['channel', 'message_id']

last = m.sort_values('measured_at').groupby(key).tail(1).copy()
last['rel'] = last.views / last.groupby('channel').views.transform('median')
last['bucket'] = pd.cut(last.age_h, [-1, 6, 24, 42, 54, 72, 120, 1e9],
                        labels=['<6', '6-24', '24-42', '42-54', '54-72', '72-120', '>120'])
print('relative views (post views / channel median) by age of the last measurement:')
print(last.groupby('bucket', observed=False).agg(n=('rel', 'size'), median_rel=('rel', 'median')), '\n')

s = m[m.age_h.between(42, 54)].drop_duplicates(key).copy()
s['pub'] = pd.to_datetime(s.post_date_utc).dt.tz_convert('Asia/Almaty')
print('strict set (42-54h): posts by publication date (Almaty time):')
print(s.pub.dt.date.value_counts().sort_index(), '\n')
print('strict set: posts by publication hour:')
print(s.pub.dt.hour.value_counts().sort_index().to_string())
