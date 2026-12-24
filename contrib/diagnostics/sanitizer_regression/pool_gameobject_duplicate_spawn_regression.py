#!/usr/bin/env python3
"""Guard pooled GameObject spawning against duplicate map entries, including grid unload/respawn."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
compiler = sys.argv[2]


def method(text, signature):
    start = text.index(signature)
    end = text.index("{", start) + 1
    depth = 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end]


pool_cpp = (root / "src/server/game/Pools/PoolMgr.cpp").read_text()
spawn_method = method(
    pool_cpp,
    "void PoolGroup<GameObject>::Spawn1Object(ActivePoolData& spawns, PoolObject* obj)",
)
respawn_method = method(
    pool_cpp,
    "void PoolGroup<GameObject>::ReSpawn1Object(ActivePoolData& spawns, PoolObject* obj)",
)
despawn_method = method(
    pool_cpp,
    "void PoolGroup<GameObject>::Despawn1Object(ActivePoolData& spawns, ObjectGuid::LowType guid)",
)

# The map-level guard must happen before allocating/loading another GameObject.
assert "GetGameObjectBySpawnIdStore().count(obj->guid)" in spawn_method
assert spawn_method.index("GetGameObjectBySpawnIdStore().count(obj->guid)") < spawn_method.index("new GameObject")
assert "GetGameObjectBySpawnIdStore().equal_range(guid)" in despawn_method

source = r'''
#include <cassert>
#include <cstdint>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>
#include <vector>

using uint32 = std::uint32_t;
using int32 = std::int32_t;

enum class HighGuid
{
    GameObject
};

struct ObjectGuid
{
    using LowType = uint32;
    std::uint64_t value = 0;

    template <HighGuid high>
    static ObjectGuid Create(uint32 entry, uint32 spawnId)
    {
        static_assert(high == HighGuid::GameObject);
        return ObjectGuid{(std::uint64_t(entry) << 32) | spawnId};
    }
};

struct Map;
struct GameObject;

struct GameObjectData
{
    uint32 id = 0;
    int32 mapid = 0;
    float posX = 0.0f;
    float posY = 0.0f;
    uint32 gameEventId = 0;
};

struct ObjectMgr
{
    std::map<uint32, GameObjectData> gameobjects;
    std::set<uint32> gridGuids;
    uint32 addToGridCalls = 0;

    GameObjectData const* GetGOData(uint32 guid) const
    {
        auto itr = gameobjects.find(guid);
        return itr == gameobjects.end() ? nullptr : &itr->second;
    }

    void AddGameobjectToGrid(uint32 guid, GameObjectData const*)
    {
        gridGuids.insert(guid);
        ++addToGridCalls;
    }
};

ObjectMgr objectMgr;
ObjectMgr* sObjectMgr = &objectMgr;

struct GameEventMgr
{
    bool IsActiveEvent(uint32) const { return true; }
};

GameEventMgr gameEventMgr;
GameEventMgr* sGameEventMgr = &gameEventMgr;

struct Map
{
    struct SpawnStore
    {
        std::unordered_multimap<uint32, GameObject*> entries;

        std::size_t count(uint32 spawnId) const { return entries.count(spawnId); }
        std::pair<std::unordered_multimap<uint32, GameObject*>::iterator,
                  std::unordered_multimap<uint32, GameObject*>::iterator>
        equal_range(uint32 spawnId) { return entries.equal_range(spawnId); }
    };

    SpawnStore spawnStore;
    std::unordered_map<std::uint64_t, GameObject*> objects;
    std::unordered_set<GameObject*> live;
    bool gridLoaded = true;
    uint32 loadCalls = 0;
    uint32 addToMapCalls = 0;
    uint32 visibilityRefreshes = 0;
    uint32 gridLoadCalls = 0;

    ~Map();

    SpawnStore& GetGameObjectBySpawnIdStore() { return spawnStore; }
    bool IsGridLoaded(float, float) const { return gridLoaded; }

    bool AddToMap(GameObject* go);
    GameObject* GetGameObject(ObjectGuid guid);
    void RemoveFromWorld(GameObject* go);
    void UnloadGrid();
    void LoadGrid();
};

struct GameObject
{
    Map* map = nullptr;
    uint32 spawnId = 0;
    uint32 entry = 0;
    uint32 loadIndex = 0;
    bool inWorld = false;
    bool listedForRemoval = false;

    ~GameObject();

    std::uint64_t key() const { return (std::uint64_t(entry) << 32) | spawnId; }
    bool IsInWorld() const { return inWorld; }
    Map* GetMap() const { return map; }
    bool isSpawnedByDefault() const { return true; }

    bool LoadGameObjectFromDB(uint32 guid, Map* owner, bool addToMap)
    {
        GameObjectData const* data = sObjectMgr->GetGOData(guid);
        if (!data)
            return false;

        assert(owner->live.insert(this).second);
        map = owner;
        spawnId = guid;
        entry = data->id;
        loadIndex = ++map->loadCalls;
        if (addToMap)
            return map->AddToMap(this);
        return true;
    }

    void AddToWorld()
    {
        if (inWorld)
            return;
        inWorld = true;
        map->spawnStore.entries.insert(std::make_pair(spawnId, this));
        map->objects[key()] = this;
    }

    void RemoveFromWorld()
    {
        if (!inWorld)
            return;
        inWorld = false;
        auto range = map->spawnStore.entries.equal_range(spawnId);
        for (auto itr = range.first; itr != range.second;)
        {
            if (itr->second == this)
                itr = map->spawnStore.entries.erase(itr);
            else
                ++itr;
        }
        map->objects.erase(key());
    }

    void AddObjectToRemoveList()
    {
        listedForRemoval = true;
        RemoveFromWorld();
    }
};

GameObject::~GameObject()
{
    if (map)
        map->live.erase(this);
}

Map::~Map()
{
    std::vector<GameObject*> remaining(live.begin(), live.end());
    for (GameObject* go : remaining)
        delete go;
}

bool Map::AddToMap(GameObject* go)
{
    ++addToMapCalls;
    go->map = this;
    if (go->IsInWorld())
    {
        ++visibilityRefreshes;
        return true;
    }
    go->AddToWorld();
    return true;
}

GameObject* Map::GetGameObject(ObjectGuid guid)
{
    auto itr = objects.find(guid.value);
    return itr == objects.end() ? nullptr : itr->second;
}

void Map::RemoveFromWorld(GameObject* go)
{
    go->RemoveFromWorld();
}

void Map::UnloadGrid()
{
    gridLoaded = false;
    std::unordered_set<GameObject*> doomed;
    for (auto const& entry : spawnStore.entries)
        doomed.insert(entry.second);
    for (GameObject* go : doomed)
    {
        go->RemoveFromWorld();
        delete go;
    }
}

void Map::LoadGrid()
{
    gridLoaded = true;
    ++gridLoadCalls;
    for (uint32 guid : sObjectMgr->gridGuids)
    {
        GameObject* go = new GameObject;
        if (!go->LoadGameObjectFromDB(guid, this, false))
        {
            delete go;
            continue;
        }
        if (!AddToMap(go))
            delete go;
    }
}

struct ActivePoolData
{
    Map* map = nullptr;
    Map* GetMap() const { return map; }
};

struct PoolObject
{
    uint32 guid = 0;
    float chance = 0.0f;
};

template <class T>
struct PoolGroup;

template <>
struct PoolGroup<GameObject>
{
    void Spawn1Object(ActivePoolData& spawns, PoolObject* obj);
    void ReSpawn1Object(ActivePoolData& spawns, PoolObject* obj);
    void Despawn1Object(ActivePoolData& spawns, ObjectGuid::LowType guid);
};
''' + r'''
''' + spawn_method + "\n" + respawn_method + "\n" + despawn_method + r'''

void resetDatabase()
{
    objectMgr.gameobjects.clear();
    objectMgr.gridGuids.clear();
    objectMgr.addToGridCalls = 0;
    objectMgr.gameobjects[100] = GameObjectData{500, 0, 1.0f, 2.0f, 0};
}

ObjectGuid fullGuid()
{
    return ObjectGuid::Create<HighGuid::GameObject>(500, 100);
}

int main()
{
    PoolObject obj;
    obj.guid = 100;

    // A grid-loaded spawn already registered on the map must not be duplicated
    // by a pool spawn pass.
    {
        resetDatabase();
        Map map;
        ActivePoolData spawns;
        spawns.map = &map;
        PoolGroup<GameObject> group;

        GameObject* existing = new GameObject;
        assert(existing->LoadGameObjectFromDB(100, &map, false));
        assert(map.AddToMap(existing));
        assert(map.spawnStore.count(100) == 1);
        uint32 const loadsBefore = map.loadCalls;

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == loadsBefore); // no second GameObject constructed
        assert(map.spawnStore.count(100) == 1);
        assert(map.GetGameObject(ObjectGuid{existing->key()}) == existing);
    }

    // Grid unload removes the spawn from the map store; the next grid load
    // recreates it and a later pool pass still must not duplicate it.
    {
        resetDatabase();
        Map map;
        ActivePoolData spawns;
        spawns.map = &map;
        PoolGroup<GameObject> group;

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 1 && map.spawnStore.count(100) == 1);
        GameObject* first = map.GetGameObject(fullGuid());
        assert(first);
        assert(first->loadIndex == 1);

        map.UnloadGrid();
        assert(!map.gridLoaded);
        assert(map.spawnStore.count(100) == 0);
        assert(map.objects.empty());

        // Pool spawning while the grid is unloaded only registers the spawn for
        // the next grid load; it must not construct an unmanaged object.
        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 1);
        assert(map.spawnStore.count(100) == 0);
        assert(objectMgr.gridGuids.count(100) == 1);

        map.LoadGrid();
        assert(map.loadCalls == 2);
        assert(map.spawnStore.count(100) == 1);
        GameObject* reloaded = map.GetGameObject(fullGuid());
        assert(reloaded && reloaded != first && reloaded->loadIndex == 2);

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 2); // grid-loaded object is reused, not duplicated
        assert(map.spawnStore.count(100) == 1);
        assert(map.GetGameObject(fullGuid()) == reloaded);
    }

    // After a grid unload clears the store, a pool spawn on a loaded grid can
    // create the object again (the guard must not latch onto stale state).
    {
        resetDatabase();
        Map map;
        ActivePoolData spawns;
        spawns.map = &map;
        PoolGroup<GameObject> group;

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 1 && map.spawnStore.count(100) == 1);

        map.UnloadGrid();
        map.gridLoaded = true;
        assert(map.spawnStore.count(100) == 0);

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 2);
        assert(map.spawnStore.count(100) == 1);
        GameObject* recreated = map.GetGameObject(fullGuid());
        assert(recreated && recreated->loadIndex == 2);

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 2);
        assert(map.spawnStore.count(100) == 1);
        assert(map.GetGameObject(fullGuid()) == recreated);
    }

    // Pool despawn/removal and the triggerFrom respawn path must keep working:
    // removal clears the store, Spawn1Object recreates once, and
    // ReSpawn1Object re-adds the existing object without allocating another.
    {
        resetDatabase();
        Map map;
        ActivePoolData spawns;
        spawns.map = &map;
        PoolGroup<GameObject> group;

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 1 && map.spawnStore.count(100) == 1);

        group.Despawn1Object(spawns, 100);
        assert(map.spawnStore.count(100) == 0);
        assert(map.objects.empty());

        group.Spawn1Object(spawns, &obj);
        assert(map.loadCalls == 2);
        assert(map.spawnStore.count(100) == 1);
        GameObject* respawned = map.GetGameObject(fullGuid());
        assert(respawned && respawned->loadIndex == 2);

        uint32 const refreshesBefore = map.visibilityRefreshes;
        group.ReSpawn1Object(spawns, &obj);
        assert(map.loadCalls == 2);
        assert(map.spawnStore.count(100) == 1);
        assert(map.visibilityRefreshes == refreshesBefore + 1);
        assert(map.GetGameObject(fullGuid()) == respawned);
    }
}
'''

with tempfile.TemporaryDirectory(prefix="loa-pool-gameobject-") as directory:
    cpp = Path(directory) / "test.cpp"
    binary = Path(directory) / "test"
    cpp.write_text(source)
    subprocess.run([compiler, "-std=c++20", "-O1", "-g",
                    "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                    str(cpp), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True, env=dict(
        os.environ, ASAN_OPTIONS="halt_on_error=1:detect_leaks=1",
        UBSAN_OPTIONS="halt_on_error=1"))

print("PASS: pooled GameObjects avoid duplicates across grid load/unload and keep respawn behavior")
