/*
Multicram for OBS: the dock
Copyright (C) 2026 armeniabot

This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License along
with this program. If not, see <https://www.gnu.org/licenses/>
*/

/*
 * Shows what the Multicram app reports (set_status, about once a second) and turns its
 * buttons into "action" events for the app. If the app goes quiet, it offers to open it.
 */

#include <obs-module.h>
#include <obs-frontend-api.h>
#include <util/platform.h>
#include <util/bmem.h>

#include <QDateTime>
#include <QFileInfo>
#include <QHBoxLayout>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QMetaObject>
#include <QPointer>
#include <QProcess>
#include <QPushButton>
#include <QTimer>
#include <QVBoxLayout>
#include <QWidget>

extern "C" void multicram_emit_action(const char *id);

static QString config_file(const char *name)
{
	char *p = obs_module_config_path(name);
	QString s = QString::fromUtf8(p ? p : "");
	bfree(p);
	return s;
}

static QString load_app_path()
{
	QString f = config_file("app_path.txt");
	char *txt = f.isEmpty() ? nullptr : os_quick_read_utf8_file(f.toUtf8().constData());
	QString s = QString::fromUtf8(txt ? txt : "").trimmed();
	bfree(txt);
	return s;
}

static void save_app_path(const QString &path)
{
	char *dir = obs_module_config_path("");
	if (dir) {
		os_mkdirs(dir);
		bfree(dir);
	}
	QString f = config_file("app_path.txt");
	if (!f.isEmpty())
		os_quick_write_utf8_file(f.toUtf8().constData(), path.toUtf8().constData(), path.toUtf8().size(),
					 false);
}

static const char *dot_color(const QString &c)
{
	if (c == "red")
		return "#E0393E";
	if (c == "green")
		return "#22B573";
	if (c == "amber")
		return "#E8A33D";
	return "#7A8191";
}

class MulticramDock : public QWidget {
public:
	explicit MulticramDock(QWidget *parent) : QWidget(parent)
	{
		auto *outer = new QVBoxLayout(this);
		outer->setContentsMargins(10, 10, 10, 10);
		outer->setSpacing(8);

		auto *head = new QHBoxLayout();
		head->setSpacing(8);
		dot = new QLabel(this);
		dot->setFixedSize(12, 12);
		title = new QLabel(this);
		QFont f = title->font();
		f.setBold(true);
		f.setPointSizeF(f.pointSizeF() * 1.25);
		title->setFont(f);
		head->addWidget(dot, 0, Qt::AlignVCenter);
		head->addWidget(title, 1);
		outer->addLayout(head);

		detail = new QLabel(this);
		detail->setWordWrap(true);
		outer->addWidget(detail);

		buttonRow = new QVBoxLayout();
		buttonRow->setSpacing(6);
		outer->addLayout(buttonRow);

		openButton = new QPushButton(QString::fromUtf8("Open Multicram"), this);
		connect(openButton, &QPushButton::clicked, this, [this]() {
			if (!appPath.isEmpty() && QFileInfo::exists(appPath))
				QProcess::startDetached(appPath, {});
		});
		outer->addWidget(openButton);
		outer->addStretch(1);

		appPath = load_app_path();
		auto *timer = new QTimer(this);
		connect(timer, &QTimer::timeout, this, [this]() { refreshStale(); });
		timer->start(1000);
		refreshStale();
	}

	void apply(const QString &json)
	{
		QJsonObject o = QJsonDocument::fromJson(json.toUtf8()).object();
		lastUpdate = QDateTime::currentMSecsSinceEpoch();
		QString path = o.value("app_path").toString();
		if (!path.isEmpty() && path != appPath) {
			appPath = path;
			save_app_path(path);
		}
		setDot(o.value("color").toString());
		title->setText(o.value("title").toString(QString::fromUtf8("Multicram")));
		detail->setText(o.value("detail").toString());
		detail->setVisible(!detail->text().isEmpty());

		QJsonArray actions = o.value("actions").toArray();
		QString sig = QString::fromUtf8(QJsonDocument(actions).toJson(QJsonDocument::Compact));
		if (sig != actionSig) {
			actionSig = sig;
			for (QPushButton *b : buttons)
				b->deleteLater();
			buttons.clear();
			for (const QJsonValue &v : actions) {
				QJsonObject a = v.toObject();
				auto *b = new QPushButton(a.value("label").toString(), this);
				QByteArray id = a.value("id").toString().toUtf8();
				if (a.value("primary").toBool())
					b->setDefault(true);
				connect(b, &QPushButton::clicked, this,
					[id]() { multicram_emit_action(id.constData()); });
				buttonRow->addWidget(b);
				buttons.append(b);
			}
		}
		refreshStale();
	}

private:
	void setDot(const QString &c)
	{
		dot->setStyleSheet(QString::fromUtf8("background:%1;border-radius:6px;").arg(dot_color(c)));
	}

	void refreshStale()
	{
		bool stale = lastUpdate == 0 || QDateTime::currentMSecsSinceEpoch() - lastUpdate > 4000;
		for (QPushButton *b : buttons)
			b->setVisible(!stale);
		openButton->setVisible(stale && !appPath.isEmpty());
		if (stale) {
			setDot("grey");
			title->setText(QString::fromUtf8("Multicram isn’t open"));
			detail->setText(appPath.isEmpty()
						? QString::fromUtf8("Open Multicram once and this panel connects by itself.")
						: QString::fromUtf8("Open it to run your show or recording from here."));
			detail->setVisible(true);
		}
	}

	QLabel *dot = nullptr;
	QLabel *title = nullptr;
	QLabel *detail = nullptr;
	QVBoxLayout *buttonRow = nullptr;
	QPushButton *openButton = nullptr;
	QList<QPushButton *> buttons;
	QString actionSig;
	QString appPath;
	qint64 lastUpdate = 0;
};

static QPointer<MulticramDock> dock;

extern "C" void multicram_dock_create(void)
{
	if (dock)
		return;
	auto *main = static_cast<QWidget *>(obs_frontend_get_main_window());
	dock = new MulticramDock(main);
	if (!obs_frontend_add_dock_by_id("multicram-dock", obs_module_text("Multicram"), dock)) {
		delete dock;
		dock = nullptr;
	}
}

extern "C" void multicram_dock_set_status(const char *json)
{
	QPointer<MulticramDock> d = dock;
	if (!d)
		return;
	QString s = QString::fromUtf8(json ? json : "{}");
	QMetaObject::invokeMethod(
		d.data(),
		[d, s]() {
			if (d)
				d->apply(s);
		},
		Qt::QueuedConnection);
}
