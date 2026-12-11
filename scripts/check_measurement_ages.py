import sqlite3, pandas as pd
c = sqlite3.connect('data/raw/telegram_raw.db')
m = pd.read_sql("""select m.channel, m.message_id, m.measured_at, m.views, p.post_date_utc
                   from measurements m join posts p using(channel, message_id)
                   where p.is_deleted=0""", c)
m['age_h'] = (pd.to_datetime(m.measured_at) - pd.to_datetime(m.post_date_utc)).dt.total_seconds() / 3600
key = ['channel', 'message_id']
print('measurements per post:\n', m.groupby(key).size().value_counts().sort_index(), '\n')
m['bucket'] = pd.cut(m.age_h, [-1, 24, 42, 54, 72, 120, 1e9], labels=['<24', '24-42', '42-54', '54-72', '72-120', '>120'])
print('posts having a measurement in age bucket (hours):\n',
      m.drop_duplicates(key + ['bucket']).groupby('bucket', observed=False).size(), '\n')
print('posts with any measurement >=42h:', m[m.age_h >= 42][key].drop_duplicates().shape[0], '\n')
a = m[m.age_h.between(42, 54)].assign(d=lambda d: (d.age_h - 48).abs()).sort_values('d').drop_duplicates(key)[key + ['views']]
b = m[m.age_h.between(54, 120)].sort_values('age_h').drop_duplicates(key)[key + ['views']]
j = a.merge(b, on=key, suffixes=('_48', '_later'))
j = j[j.views_48 > 0]
print('posts with both 42-54h and 54-120h:', len(j))
if len(j):
    print('views_later / views_48 quantiles:\n', (j.views_later / j.views_48).quantile([.1, .25, .5, .75, .9]), '\n')
print('posts per channel:\n', pd.read_sql("select channel, count(*) n from posts where is_deleted=0 group by channel order by n", c))
print('posts per day:\n', pd.read_sql("select substr(post_date_utc,1,10) d, count(*) n from posts where is_deleted=0 group by d", c))
want = [l.split(',')[0] for l in open('collection/channels.csv', encoding='utf-8-sig').read().splitlines()[1:] if ',0,' in l]
have = set(pd.read_sql("select distinct channel from posts", c).channel)
print('main channels with no posts:', [w for w in want if w not in have])
