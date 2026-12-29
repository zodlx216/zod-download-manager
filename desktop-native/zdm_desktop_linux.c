/*
 * ZOD Download Manager 3.0 — Native Linux Standalone Desktop GUI Window
 * Uses native GTK 3 + WebKit2GTK 4.1 (zero external browser process required).
 *
 * Build:
 *   gcc -O2 -Wall -Wextra desktop-native/zdm_desktop_linux.c -o bin/zdm-desktop \
 *       $(pkg-config --cflags --libs gtk+-3.0 webkit2gtk-4.1)
 */

#include <gtk/gtk.h>
#include <webkit2/webkit2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    GtkWidget *window;
    WebKitWebView *webview;
    int smoke_test;
} ZdmApp;

static gboolean on_context_menu(
    WebKitWebView *web_view,
    WebKitContextMenu *context_menu,
    GdkEvent *event,
    WebKitHitTestResult *hit_test_result,
    gpointer user_data)
{
    (void)web_view;
    (void)context_menu;
    (void)event;
    (void)hit_test_result;
    (void)user_data;
    const char *dev = getenv("ZDM_DEVTOOLS");
    if (dev && strcmp(dev, "1") == 0) {
        return FALSE; /* Allow context menu in developer mode */
    }
    /* Allow copy/paste menu inside text inputs, hide browser menu elsewhere */
    if (webkit_hit_test_result_context_is_editable(hit_test_result) ||
        webkit_hit_test_result_context_is_selection(hit_test_result)) {
        return FALSE;
    }
    return TRUE;
}

static gboolean on_decide_policy(
    WebKitWebView *web_view,
    WebKitPolicyDecision *decision,
    WebKitPolicyDecisionType decision_type,
    gpointer user_data)
{
    (void)web_view;
    (void)user_data;
    if (decision_type == WEBKIT_POLICY_DECISION_TYPE_NEW_WINDOW_ACTION ||
        decision_type == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION) {
        WebKitNavigationPolicyDecision *nav = WEBKIT_NAVIGATION_POLICY_DECISION(decision);
        WebKitNavigationAction *action = webkit_navigation_policy_decision_get_navigation_action(nav);
        WebKitURIRequest *req = webkit_navigation_action_get_request(action);
        const char *uri = webkit_uri_request_get_uri(req);
        if (uri && strncmp(uri, "http://127.0.0.1:", 17) != 0 &&
            strncmp(uri, "about:", 6) != 0 &&
            strncmp(uri, "blob:", 5) != 0 &&
            strncmp(uri, "data:", 5) != 0) {
            /* Open external links in the user's default browser instead of navigating away */
            gtk_show_uri_on_window(NULL, uri, GDK_CURRENT_TIME, NULL);
            webkit_policy_decision_ignore(decision);
            return TRUE;
        }
    }
    return FALSE;
}

static gboolean smoke_finish_cb(gpointer user_data) {
    ZdmApp *app = (ZdmApp *)user_data;
    const char *title = webkit_web_view_get_title(app->webview);
    printf("ZDM_NATIVE_GUI_OK title=%s\n", title ? title : "");
    fflush(stdout);
    gtk_main_quit();
    return G_SOURCE_REMOVE;
}

static void on_load_changed(WebKitWebView *web_view, WebKitLoadEvent load_event, gpointer user_data) {
    ZdmApp *app = (ZdmApp *)user_data;
    if (load_event == WEBKIT_LOAD_FINISHED) {
        const char *title = webkit_web_view_get_title(web_view);
        if (title && title[0] != '\0') {
            gtk_window_set_title(GTK_WINDOW(app->window), title);
        }
        if (app->smoke_test) {
            g_timeout_add(400, smoke_finish_cb, app);
        }
    }
}

static void on_destroy(GtkWidget *widget, gpointer user_data) {
    (void)widget;
    (void)user_data;
    gtk_main_quit();
}

int main(int argc, char **argv) {
    const char *url = NULL;
    const char *icon_path = NULL;
    int smoke_test = 0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--smoke-test") == 0) {
            smoke_test = 1;
        } else if (strcmp(argv[i], "--icon") == 0 && i + 1 < argc) {
            icon_path = argv[++i];
        } else if (!url) {
            url = argv[i];
        }
    }

    if (!url || strncmp(url, "http://127.0.0.1:", 17) != 0) {
        fprintf(stderr, "Usage: %s http://127.0.0.1:<port>/#<token> [--icon /path/logo.png] [--smoke-test]\n", argv[0]);
        return 2;
    }

    /* Request dark GTK window chrome where supported */
    g_setenv("GTK_CSD", "0", FALSE);

    if (!gtk_init_check(&argc, &argv)) {
        fprintf(stderr, "zdm-desktop: no graphical display available\n");
        return 2;
    }

    GtkSettings *gtk_settings = gtk_settings_get_default();
    if (gtk_settings) {
        g_object_set(gtk_settings, "gtk-application-prefer-dark-theme", TRUE, NULL);
    }

    gdk_set_program_class("zdm");

    ZdmApp app;
    memset(&app, 0, sizeof(app));
    app.smoke_test = smoke_test;

    GtkWidget *window = gtk_window_new(GTK_WINDOW_TOPLEVEL);
    app.window = window;
    gtk_window_set_title(GTK_WINDOW(window), "ZOD Download Manager");
    gtk_window_set_default_size(GTK_WINDOW(window), 1240, 800);
    gtk_widget_set_size_request(window, 860, 560);
    gtk_window_set_position(GTK_WINDOW(window), GTK_WIN_POS_CENTER);

    if (icon_path && g_file_test(icon_path, G_FILE_TEST_IS_REGULAR)) {
        gtk_window_set_icon_from_file(GTK_WINDOW(window), icon_path, NULL);
    }

    /* Apply ZDM dark background color (#100020) so there is zero white flash */
    GtkCssProvider *css = gtk_css_provider_new();
    gtk_css_provider_load_from_data(css, "window { background-color: #100020; }", -1, NULL);
    gtk_style_context_add_provider(
        gtk_widget_get_style_context(window),
        GTK_STYLE_PROVIDER(css),
        GTK_STYLE_PROVIDER_PRIORITY_APPLICATION
    );
    g_object_unref(css);

    WebKitSettings *wk_settings = webkit_settings_new();
    webkit_settings_set_enable_javascript(wk_settings, TRUE);
    webkit_settings_set_enable_html5_local_storage(wk_settings, TRUE);
    webkit_settings_set_enable_smooth_scrolling(wk_settings, TRUE);
    webkit_settings_set_javascript_can_access_clipboard(wk_settings, TRUE);
    const char *dev = getenv("ZDM_DEVTOOLS");
    if (dev && strcmp(dev, "1") == 0) {
        webkit_settings_set_enable_developer_extras(wk_settings, TRUE);
    }

    WebKitWebView *webview = WEBKIT_WEB_VIEW(webkit_web_view_new_with_settings(wk_settings));
    g_object_unref(wk_settings);
    app.webview = webview;

    GdkRGBA bg = { 16.0 / 255.0, 0.0, 32.0 / 255.0, 1.0 };
    webkit_web_view_set_background_color(webview, &bg);

    g_signal_connect(webview, "context-menu", G_CALLBACK(on_context_menu), &app);
    g_signal_connect(webview, "decide-policy", G_CALLBACK(on_decide_policy), &app);
    g_signal_connect(webview, "load-changed", G_CALLBACK(on_load_changed), &app);
    g_signal_connect(window, "destroy", G_CALLBACK(on_destroy), &app);

    gtk_container_add(GTK_CONTAINER(window), GTK_WIDGET(webview));
    webkit_web_view_load_uri(webview, url);

    gtk_widget_show_all(window);
    gtk_main();
    return 0;
}
