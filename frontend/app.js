"use strict";

const view = document.querySelector("#view");
const notice = document.querySelector("#notice");
const account = document.querySelector("#account");
const state = { user: null, query: "", tag: "", offset: 0 };
const statusNames = { want_to_watch: "想看", watching: "在看", watched: "看过" };
const starFields = ["one", "two", "three", "four", "five"];

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name === "class") node.className = value;
    else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else node.setAttribute(name, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

const heading = (text) => el("h1", {}, text);
const label = (text, input) => el("label", {}, text, input);
const link = (url, text) => el("a", { href: url }, text);
const paragraph = (text, klass = "") => el("p", { class: klass }, text);
const panel = (...children) => el("section", { class: "panel" }, children);
const movieLink = (movie) => link("#movie/" + movie.movie_id, movie.title);

function rows(items, render, empty = "暂无记录") {
  if (!items.length) return paragraph(empty, "muted");
  return el("ul", { class: "rows" }, items.map((item) => el("li", {}, render(item))));
}

async function api(path, method = "GET", body) {
  const options = { method };
  if (body !== undefined) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(body);
  }
  const result = await fetch("/api" + path, options);
  if (result.status === 204) return null;
  const payload = await result.json();
  if (!result.ok) {
    const detail = Array.isArray(payload.detail)
      ? payload.detail.map((error) => `${error.loc.at(-1)} ${error.msg}`).join("，")
      : payload.detail;
    const error = new Error(detail || "请求失败");
    error.status = result.status;
    throw error;
  }
  return payload;
}

function message(text, error = false) {
  notice.textContent = text;
  notice.classList.toggle("error", error);
}

async function act(control, work) {
  control.disabled = true;
  message("");
  try {
    await work();
  } catch (error) {
    message(error.message, true);
  } finally {
    control.disabled = false;
  }
}

function button(text, work) {
  return el("button", { type: "button", onclick: (event) => act(event.currentTarget, work) }, text);
}

function form(text, handler, inputs, klass = "") {
  const submit = el("button", { type: "submit" }, text);
  return el("form", {
    class: klass,
    onsubmit: (event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      act(submit, () => handler(data));
    },
  }, inputs, submit);
}

function select(name, options, selected) {
  const field = el("select", { name }, options.map(([value, text]) => el("option", { value }, text)));
  if (selected != null) field.value = String(selected);
  return field;
}

async function change(path, method, body, success) {
  await api(path, method, body);
  await render();
  message(success);
}

function accountNav() {
  account.replaceChildren(...(state.user
    ? [link("#me", state.user.nickname + " · 个人记录"), button("退出", async () => {
      await api("/auth/logout", "POST");
      state.user = null;
      accountNav();
      if (location.hash === "#me") location.hash = "#movies";
      else await render();
      message("已退出登录");
    })]
    : [link("#login", "登录"), link("#register", "注册")]));
}

async function browserMovies() {
  const params = new URLSearchParams({ q: state.query, limit: 20, offset: state.offset });
  if (state.tag) params.set("tag_id", state.tag);
  const [tags, movies] = await Promise.all([api("/tags"), api("/movies?" + params)]);
  const filters = form("搜索", async (data) => {
    state.query = data.get("q");
    state.tag = data.get("tag_id");
    state.offset = 0;
    await render();
  }, [
    label("电影名称", el("input", { name: "q", value: state.query, maxlength: 255 })),
    label("标签", select("tag_id", [["", "全部标签"], ...tags.map(t => [t.tag_id, t.tag_name])], state.tag)),
  ], "inline");
  const cards = movies.map((movie) => panel(
    el("h3", {}, movieLink(movie)), paragraph(`${movie.release_year} 年 · 外部评分 ${movie.douban_score} / 10`, "muted"),
    paragraph(movie.rating_count ? `平台 ${movie.average_rating} / 5 · ${movie.rating_count} 人评分` : "平台暂无评分"),
  ));
  const movePage = (delta) => async () => { state.offset += delta; await render(); };
  return [
    heading("电影"), filters, el("h2", {}, "电影列表"),
    cards.length ? el("div", { class: "grid" }, cards) : paragraph("没有符合条件的电影", "muted"),
    el("div", { class: "actions" },
      state.offset > 0 && button("上一页", movePage(-20)),
      cards.length === 20 && button("下一页", movePage(20)),
    ),
  ];
}

function authForm(registering) {
  return [
    heading(registering ? "注册" : "登录"),
    panel(form(registering ? "创建账号" : "登录", async (data) => {
      const body = Object.fromEntries(data);
      if (registering) await api("/auth/register", "POST", body);
      state.user = await api("/auth/login", "POST", { username: body.username, password: body.password });
      accountNav();
      location.hash = "#movies";
    }, [
      label("用户名", el("input", { name: "username", required: "", maxlength: 50, autocomplete: "username" })),
      registering && label("昵称", el("input", { name: "nickname", required: "", maxlength: 50 })),
      label("密码", el("input", {
        name: "password", required: "", type: "password", maxlength: 128,
        minlength: registering ? 8 : 1, autocomplete: registering ? "new-password" : "current-password",
      })),
    ])),
  ];
}

function movieActions(movie) {
  const base = "/movies/" + movie.movie_id;
  const myReview = movie.reviews.find((review) => review.user_id === state.user.user_id);
  return el("div", { class: "grid" },
    panel(
      el("h3", {}, "我的评分"),
      form(movie.my_rating ? "修改评分" : "提交评分", (data) => change(
        base + "/rating", movie.my_rating ? "PUT" : "POST", { rating: Number(data.get("rating")) }, "评分已保存",
      ), [label("星级", select("rating", [1, 2, 3, 4, 5].map(n => [n, n + " 星"]), movie.my_rating ?? 5))]),
      movie.my_rating && button("删除评分", () => change(base + "/rating", "DELETE", undefined, "评分已删除")),
    ),
    panel(
      el("h3", {}, "我的观看状态"),
      form("保存状态", (data) => change(base + "/status", "PUT", { status: data.get("status") }, "状态已保存"),
        [label("观看状态", select("status", Object.entries(statusNames), movie.my_status))]),
      movie.my_status && button("删除状态", () => change(base + "/status", "DELETE", undefined, "状态已删除")),
    ),
    panel(
      el("h3", {}, "我的短评"),
      form(myReview ? "修改短评" : "发表短评", (data) => change(
        base + "/review", myReview ? "PUT" : "POST", { content: data.get("content") }, "短评已保存",
      ), [label("短评内容", el("textarea", { name: "content", required: "", rows: 3 }, myReview?.content ?? ""))]),
      myReview && button("删除短评", () => change(base + "/review", "DELETE", undefined, "短评已删除")),
    ),
  );
}

async function movieDetails(id) {
  const movie = await api("/movies/" + id);
  const fromMovieLens = movie.douban_url === `https://movielens.org/movies/${movie.douban_id}`;
  const source = movie.douban_url === `https://movie.douban.com/subject/${movie.douban_id}/`
    && /^\d+$/.test(movie.douban_id) ? link(movie.douban_url, "豆瓣来源")
      : fromMovieLens && /^\d+$/.test(movie.douban_id) ? link(movie.douban_url, "MovieLens 来源") : null;
  return [
    link("#movies", "返回电影列表"), heading(movie.title),
    paragraph(`${movie.release_year} 年 · 导演 ${movie.directors.map(d => d.name).join("、")}`),
    paragraph(movie.tags.map((t) => t.tag_name).join(" · "), "muted"),
    paragraph(movie.summary),
    panel(el("h3", {}, "平台评分"), paragraph(`平均分 ${movie.average_rating ?? "暂无"} · ${movie.rating_count} 人评分`),
      paragraph(starFields.map((field, i) => `${i + 1} 星 ${movie[field + "_star_count"]}`).join("　"), "count")),
    state.user ? movieActions(movie) : link("#login", "登录后可评分、写短评或标记状态"),
    el("h2", {}, "平台短评"),
    rows(movie.reviews, review => [
      el("strong", {}, review.nickname), paragraph(review.content),
      el("div", { class: "actions" },
        el("span", {}, "有用 " + review.like_count),
        state.user && state.user.user_id !== review.user_id && button(review.liked_by_me ? "取消点赞" : "点赞", () => change(
          `/reviews/${review.review_id}/like`, review.liked_by_me ? "DELETE" : "POST", undefined, "点赞状态已更新",
        )),
      ),
    ], "暂无平台短评"),
    el("h2", {}, fromMovieLens ? "MovieLens 初始评分与原创演示短评" : "豆瓣初始评分与示例短评"),
    fromMovieLens && paragraph("初始分为 MovieLens 数据集均分乘以 2，满分 10。演示短评由项目原创。", "muted"),
    paragraph(`${movie.douban_score} / 10${movie.douban_rating_count == null ? "" : " · " + movie.douban_rating_count + " 人评分"}`),
    source,
    rows(movie.douban_sample_reviews, review => [el("strong", {}, review.author), paragraph(review.content)]),
  ];
}

async function ranking() {
  const entries = await api("/ranking");
  return [heading("高分榜"), rows(entries, movie => [
    movieLink(movie), el("span", {}, ` · ${movie.average_rating} / 5 · ${movie.rating_count} 人评分`),
  ], "平台暂无评分")];
}

const listLink = (list) => link("#list/" + list.list_id, list.name);

function editList(existing) {
  return form(existing ? "保存豆列" : "创建豆列", async (data) => {
    const body = { name: data.get("name"), description: data.get("description") || null };
    if (existing) {
      await change("/lists/" + existing.list_id, "PUT", body, "豆列已更新");
    } else {
      const created = await api("/lists", "POST", body);
      location.hash = "#list/" + created.list_id;
    }
  }, [
    label("豆列名称", el("input", { name: "name", value: existing?.name ?? "", required: "", maxlength: 100 })),
    label("豆列简介", el("textarea", { name: "description", rows: 2 }, existing?.description ?? "")),
  ]);
}

async function listDirectory() {
  const entries = await api("/lists");
  return [heading("豆列"), state.user && panel(editList()), rows(entries, entry => [
    listLink(entry), el("span", {}, " · " + entry.nickname),
    entry.description && paragraph(entry.description),
  ], "暂无豆列")];
}

async function listDetails(id) {
  const details = await api("/lists/" + id);
  const mine = details.user_id === state.user?.user_id;
  const base = `/lists/${id}`;
  const sections = [link("#lists", "返回豆列"), heading(details.name), paragraph(details.nickname, "muted"),
    paragraph(details.description || ""),
    el("h2", {}, "收录电影"),
    rows(details.movies, movie => [
      movieLink(movie), movie.recommendation && paragraph(movie.recommendation),
      mine && button("移除", () => change(`${base}/movies/${movie.movie_id}`, "DELETE", undefined, "已移除电影")),
    ], "豆列还没有收录电影")];
  if (mine) {
    const search = el("div");
    function showChoices(choices) {
      search.replaceChildren(choices.length ? form("收录电影", (data) => change(
        `${base}/movies/${data.get("movie")}`, "POST", { recommendation: data.get("recommendation") || null }, "电影已收录",
      ), [
        label("选择电影", select("movie", choices.map(movie => [movie.movie_id, movie.title]))),
        label("推荐语", el("input", { name: "recommendation" })),
      ]) : paragraph("没有可收录的匹配电影", "muted"));
    }
    const available = async (query) => (await api("/movies?" + new URLSearchParams({ q: query, limit: 100 })))
      .filter(movie => !details.movies.some(item => item.movie_id === movie.movie_id));
    showChoices(await available(""));
    sections.push(panel(el("h3", {}, "添加电影"),
      form("查找可收录电影", async (data) => showChoices(await available(data.get("q"))),
        [label("电影关键词", el("input", { name: "q", maxlength: 255 }))], "inline"), search),
    panel(el("h3", {}, "编辑豆列"), editList(details),
      button("删除豆列", async () => {
        await api(base, "DELETE");
        location.hash = "#lists";
      })));
  }
  return sections;
}

async function community(subject) {
  const selected = subject === undefined ? state.user?.user_id : Number(subject);
  const entries = el("div");
  const people = (items) => rows(items, user => [
    link("#community/" + user.user_id, `${user.nickname}（${user.username}）`), " ",
    state.user && user.user_id !== state.user.user_id && button(user.followed_by_me ? "取消关注" : "关注", () => change(
      `/users/${user.user_id}/follow`, user.followed_by_me ? "DELETE" : "POST", undefined, "关注状态已更新",
    )),
  ], "没有匹配的用户");
  const directory = await api("/users");
  entries.replaceChildren(people(directory));
  const sections = [heading("社区"), panel(el("h3", {}, "查找用户"),
    form("搜索用户", async (data) => {
      const matched = await api("/users?" + new URLSearchParams({ q: data.get("q") }));
      entries.replaceChildren(people(matched));
    }, [label("用户名或昵称", el("input", { name: "q", maxlength: 50 }))], "inline"), entries)];
  if (selected) {
    const user = directory.find(item => item.user_id === selected);
    const [following, followers] = await Promise.all([
      api(`/users/${selected}/following`), api(`/users/${selected}/followers`),
    ]);
    const member = (person) => link("#community/" + person.user_id, person.nickname);
    sections.push(el("h2", {}, `${user?.nickname ?? "用户"}的关注关系`),
      el("div", { class: "grid" },
        panel(el("h3", {}, "关注"), rows(following, member)),
        panel(el("h3", {}, "粉丝"), rows(followers, member))));
  }
  if (state.user) {
    const feed = await api("/feed");
    sections.push(el("h2", {}, "我的关注动态"), rows(feed, item => [
      el("strong", {}, item.nickname), ` ${item.kind === "rating" ? "评分" : "短评"} · `, movieLink(item),
      paragraph(item.kind === "rating" ? item.rating + " 星" : item.content),
      el("small", {}, new Date(item.activity_at).toLocaleString()),
    ], "所关注的用户暂无评分或短评"));
  }
  return sections;
}

async function profile() {
  if (!state.user) return [heading("个人记录"), link("#login", "登录后查看")];
  const data = await api("/me/records");
  return [heading("个人记录"), paragraph(`${state.user.nickname}（${state.user.username}）`),
    el("div", { class: "grid" },
      panel(el("h3", {}, "观看状态"), rows(data.statuses, m => [movieLink(m), " · " + statusNames[m.status]])),
      panel(el("h3", {}, "评分"), rows(data.ratings, m => [movieLink(m), " · " + m.rating + " 星"])),
      panel(el("h3", {}, "短评"), rows(data.reviews, m => [movieLink(m), paragraph(m.content)])),
      panel(el("h3", {}, "豆列"), rows(data.lists, listLink))),
  ];
}

let renderVersion = 0;

async function render() {
  const version = ++renderVersion;
  const [route, id] = (location.hash.slice(1) || "movies").split("/");
  const routes = {
    movies: browserMovies, movie: movieDetails, ranking, lists: listDirectory, list: listDetails,
    community, me: profile, login: () => authForm(false), register: () => authForm(true),
  };
  try {
    const handler = Object.hasOwn(routes, route) ? routes[route] : null;
    if (!handler || (["movie", "list"].includes(route) && !/^\d+$/.test(id))) {
      throw new Error("找不到该页面");
    }
    const result = await handler(id);
    if (version === renderVersion) view.replaceChildren(...result);
  } catch (error) {
    if (version === renderVersion) {
      view.replaceChildren(heading("页面暂不可用"));
      message(error.message, true);
    }
  }
}

window.addEventListener("hashchange", () => {
  message("");
  render();
});

async function start() {
  try {
    state.user = await api("/me");
  } catch (error) {
    if (error.status !== 401) message(error.message, true);
  }
  accountNav();
  await render();
}

start();
